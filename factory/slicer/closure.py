"""SLICE-1/2: config -> static dependency closure -> minimum file set.

Layer: factory (private tooling, D-011 — never packaged or delivered)
Depends on: AST of packages/*/src + service/src; validated quantx.yaml shape.
Implements: ``compute_closure`` — the set of source files a slice needs,
derived from the client's chosen components (mode, algorithms, custody,
state, registry, second factor, threshold, membership proof) by walking
real ``import`` statements from frozen entry modules.

Design: the closure is computed from actual imports, not a hand-maintained
file list, so it cannot drift from the code. Package ``__init__.py``
re-exports are part of the graph; slices rewrite them (generator/wiring)
so unchosen adapters/backends leave no import behind (SLICE-2).
"""

from __future__ import annotations

import ast
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

# Entry modules per chosen component. Keys mirror config option names.
SIG_CLASSICAL_MODULES = {
    "ed25519": "quantx_crypto_adapters.classical.ed25519_adapter",
    "ecdsa-p256": "quantx_crypto_adapters.classical.ecdsa_p256_adapter",
}
SIG_PQC_MODULES = {
    "ml-dsa-65": "quantx_crypto_adapters.pqc.ml_dsa_65_adapter",
    "ml-dsa-87": "quantx_crypto_adapters.pqc.ml_dsa_87_adapter",
}
KEM_CLASSICAL_MODULES = {
    "x25519": "quantx_crypto_adapters.classical.x25519_adapter",
}
KEM_PQC_MODULES = {
    "ml-kem-768": "quantx_crypto_adapters.pqc.ml_kem_768_adapter",
    "ml-kem-1024": "quantx_crypto_adapters.pqc.ml_kem_1024_adapter",
}
CUSTODY_MODULES = {
    "memory_raw": None,  # software custody: no backend module (in-memory wallet)
    "encrypted_file": "quantx_wallet.backends.encrypted_file_backend",
    "os_keychain": "quantx_wallet.backends.os_keychain_backend",
    "hsm_pkcs11": "quantx_wallet.backends.hsm_pkcs11_backend",
    "aws_kms": "quantx_wallet.backends.aws_kms_backend",
    "gcp_kms": "quantx_wallet.backends.gcp_kms_backend",
}
STATE_MODULES = {
    "memory": "quantx_core.impls.in_memory_kv_store",
    "redis": "quantx_core.impls.redis_kv_store",
}
SECOND_FACTOR_MODULES = {
    "totp": "quantx_authenticator.totp_provider",
    "hotp": "quantx_authenticator.hotp_provider",
    "push": "quantx_authenticator.push_authenticator",
    "backup_codes": "quantx_wallet.backup_code_manager",
}

# Always-present Layer 0-4 + service spine (the sidecar's fixed wiring).
SPINE_MODULES = (
    "quantx_service.config",
    "quantx_service.main",
    "quantx_service.wiring",
    "quantx_service.middleware.hybrid_tls_enforcement",
    "quantx_service.middleware.rate_limit_headers",
    "quantx_service.routers.challenge_router",
    "quantx_service.routers.session_router",
    "quantx_service.routers.verify_router",
    "quantx_core.canonicalization.jcs_canonicalizer",
    "quantx_core.impls.jcs_canonicalizer",
    "quantx_core.impls.in_memory_rate_limiter",
    "quantx_core.impls.in_memory_replay_store",
    "quantx_core.impls.system_clock",
    "quantx_registry.algorithm_registry",
    "quantx_registry.registry_config_loader",
    "quantx_registry.registry_config_signature",
    "quantx_registry.registry_role",
    "quantx_session.challenge_issuer",
    "quantx_session.challenge_record",
    "quantx_session.default_setup",
    "quantx_session.session_orchestrator",
    "quantx_session.session_token",
    "quantx_combiners.kem.kem_combiner",
    "quantx_combiners.kem.kem_hkdf_binding",
    "quantx_combiners.kem.kem_wire_format",
    "quantx_combiners.signature.signature_combiner",
    "quantx_combiners.signature.signature_mode_enforcement",
    "quantx_combiners.signature.signature_wire_format",
    "quantx_wallet.key_wallet",
    "quantx_wallet.vault_metadata",
    "quantx_wallet.device_linker",
    "quantx_wallet.backends.wallet_backend_interface",
)

THRESHOLD_MODULES = (
    "quantx_threshold.threshold_policy",
    "quantx_threshold.threshold_manager",
    "quantx_threshold.approval_record",
)
MEMBERSHIP_MODULES = (
    "quantx_zkp.merkle_tree",
    "quantx_zkp.merkle_membership_proof",
)
COMPLIANCE_MODULES = (
    "quantx_compliance.crypto_bom_model",
    "quantx_compliance.compliance_report_generator",
    "quantx_compliance.standards_catalog",
    "quantx_compliance.scanners.static_source_scanner",
    "quantx_compliance.scanners.tls_inspector",
)


@dataclass(frozen=True)
class SliceClosure:
    """Result of closure computation for one validated config."""

    modules: frozenset[str]
    files: tuple[str, ...]  # repo-relative POSIX paths, sorted
    entry_modules: tuple[str, ...]


@dataclass
class _Graph:
    module_to_file: dict[str, Path] = field(default_factory=dict)
    file_to_module: dict[Path, str] = field(default_factory=dict)
    imports: dict[str, set[str]] = field(default_factory=dict)


def build_module_index(roots: list[Path]) -> _Graph:
    """Index every .py under roots: dotted module <-> file, plus imports."""
    graph = _Graph()
    for root in roots:
        for path in sorted(root.rglob("*.py")):
            parts = list(path.relative_to(root).parts)
            if parts[-1] == "__init__.py":
                module = ".".join(parts[:-1])
            else:
                module = ".".join((*parts[:-1], parts[-1][:-3]))
            graph.module_to_file[module] = path
            graph.file_to_module[path] = module
            try:
                tree = ast.parse(path.read_text(encoding="utf-8"))
            except (SyntaxError, UnicodeDecodeError):
                graph.imports[module] = set()
                continue
            deps: set[str] = set()
            for node in ast.walk(tree):
                if isinstance(node, ast.Import):
                    deps.update(alias.name for alias in node.names)
                elif isinstance(node, ast.ImportFrom) and node.module:
                    deps.add(node.module)
            graph.imports[module] = deps
    return graph


def _resolve(dep: str, graph: _Graph) -> set[str]:
    """Resolve an import to known modules (longest-prefix match)."""
    found: set[str] = set()
    parts = dep.split(".")
    for i in range(len(parts), 0, -1):
        candidate = ".".join(parts[:i])
        if candidate in graph.module_to_file:
            found.add(candidate)
            break
    return found


def _ancestors(module: str) -> set[str]:
    parts = module.split(".")
    return {".".join(parts[:i]) for i in range(1, len(parts))}


def entry_modules_for_config(config: dict[str, Any]) -> list[str]:
    """Map a validated config dict to its chosen entry modules (SLICE-1)."""
    entries: list[str] = list(SPINE_MODULES)
    algorithms = config.get("algorithms", {}) or {}
    sig = algorithms.get("signature", {}) or {}
    kem = algorithms.get("kem", {}) or {}
    for mapping, value in (
        (SIG_CLASSICAL_MODULES, sig.get("classical")),
        (SIG_PQC_MODULES, sig.get("pqc")),
        (KEM_CLASSICAL_MODULES, kem.get("classical")),
        (KEM_PQC_MODULES, kem.get("pqc")),
    ):
        if value and value in mapping and mapping[value]:
            entries.append(mapping[value])
    custody = (config.get("custody", {}) or {}).get("backend", "memory_raw")
    custody_module = CUSTODY_MODULES.get(str(custody))
    if custody_module:
        entries.append(custody_module)
    state = (config.get("state", {}) or {}).get("backend", "memory")
    state_module = STATE_MODULES.get(str(state))
    if state_module:
        entries.append(state_module)
    for factor in config.get("second_factor", []) or []:
        module = SECOND_FACTOR_MODULES.get(str(factor))
        if module:
            entries.append(module)
    threshold = config.get("threshold", {}) or {}
    if isinstance(threshold, dict) and threshold.get("enabled"):
        entries.extend(THRESHOLD_MODULES)
    membership = config.get("membership_proof", {}) or {}
    if isinstance(membership, dict) and membership.get("backend") == "merkle":
        entries.extend(MEMBERSHIP_MODULES)
    compliance = config.get("compliance", {}) or {}
    if isinstance(compliance, dict) and compliance.get("scanners"):
        entries.extend(COMPLIANCE_MODULES)
    return entries


def compute_closure(config: dict[str, Any], roots: list[Path], repo_root: Path) -> SliceClosure:
    """Compute the minimum file set for ``config`` by import closure."""
    graph = build_module_index(roots)
    entries = entry_modules_for_config(config)
    seen: set[str] = set()
    stack = list(entries)
    while stack:
        module = stack.pop()
        if module in seen or module not in graph.module_to_file:
            continue
        seen.add(module)
        stack.extend(_ancestors(module) - seen)
        for dep in graph.imports.get(module, set()):
            stack.extend(_resolve(dep, graph) - seen)
    files = tuple(
        sorted(
            graph.module_to_file[m].relative_to(repo_root).as_posix()
            for m in seen
            if m in graph.module_to_file
        )
    )
    return SliceClosure(
        modules=frozenset(seen), files=files, entry_modules=tuple(sorted(set(entries)))
    )
