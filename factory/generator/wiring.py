"""SLICE-3: frozen wiring generation (no option menus in the slice).

Layer: factory (private tooling, D-011)
Depends on: validated config; slicer closure.
Implements: ``generate_wiring`` — emits the slice's frozen
``quantx_service/wiring.py`` replacement plus rewritten package
``__init__.py`` files containing ONLY the chosen exports. Unchosen
adapters/backends leave no import, name, or comment behind (SLICE-2).
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from factory.slicer.closure import (
    CUSTODY_MODULES,
    KEM_CLASSICAL_MODULES,
    KEM_PQC_MODULES,
    SIG_CLASSICAL_MODULES,
    SIG_PQC_MODULES,
)

# Chosen option value -> (module, exported symbol) for init rewriting.
ADAPTER_EXPORTS: dict[str, tuple[str, str]] = {
    "ed25519": ("quantx_crypto_adapters.classical.ed25519_adapter", "Ed25519Adapter"),
    "ecdsa-p256": (
        "quantx_crypto_adapters.classical.ecdsa_p256_adapter",
        "EcdsaP256Adapter",
    ),
    "x25519": ("quantx_crypto_adapters.classical.x25519_adapter", "X25519Adapter"),
    "ml-dsa-65": ("quantx_crypto_adapters.pqc.ml_dsa_65_adapter", "MlDsa65Adapter"),
    "ml-dsa-87": ("quantx_crypto_adapters.pqc.ml_dsa_87_adapter", "MlDsa87Adapter"),
    "ml-kem-768": ("quantx_crypto_adapters.pqc.ml_kem_768_adapter", "MlKem768Adapter"),
    "ml-kem-1024": (
        "quantx_crypto_adapters.pqc.ml_kem_1024_adapter",
        "MlKem1024Adapter",
    ),
}
BACKEND_EXPORTS: dict[str, tuple[str, str]] = {
    "encrypted_file": (
        "quantx_wallet.backends.encrypted_file_backend",
        "EncryptedFileBackend",
    ),
    "os_keychain": ("quantx_wallet.backends.os_keychain_backend", "OSKeychainBackend"),
    "hsm_pkcs11": ("quantx_wallet.backends.hsm_pkcs11_backend", "HsmPkcs11Backend"),
    "aws_kms": ("quantx_wallet.backends.aws_kms_backend", "AwsKmsBackend"),
    "gcp_kms": ("quantx_wallet.backends.gcp_kms_backend", "GcpKmsBackend"),
}


def chosen_algorithms(config: dict[str, Any]) -> list[str]:
    algorithms = config.get("algorithms", {}) or {}
    sig = algorithms.get("signature", {}) or {}
    kem = algorithms.get("kem", {}) or {}
    values = [sig.get("classical"), sig.get("pqc"), kem.get("classical"), kem.get("pqc")]
    return [str(v) for v in values if v]


def _init_for(package: str, exports: list[tuple[str, str]]) -> str:
    lines = [
        f'"""Frozen {package} exports for this slice (factory-generated, SLICE-3)."""',
        "",
        "from __future__ import annotations",
        "",
    ]
    for module, symbol in exports:
        lines.append(f"from {module} import {symbol}")
    names = ", ".join(f'"{symbol}"' for _module, symbol in exports)
    lines += ["", f"__all__ = [{names}]", ""]
    return "\n".join(lines)


def rewrite_inits(output_dir: Path, config: dict[str, Any]) -> None:
    """Rewrite adapters/wallet __init__ files to chosen exports only."""
    adapters_root = output_dir / "quantx_crypto_adapters"
    chosen = chosen_algorithms(config)
    classical = [
        ADAPTER_EXPORTS[a]
        for a in chosen
        if a in ADAPTER_EXPORTS and (a in SIG_CLASSICAL_MODULES or a in KEM_CLASSICAL_MODULES)
    ]
    pqc = [
        ADAPTER_EXPORTS[a]
        for a in chosen
        if a in ADAPTER_EXPORTS and (a in SIG_PQC_MODULES or a in KEM_PQC_MODULES)
    ]
    if (adapters_root / "classical").is_dir():
        (adapters_root / "classical" / "__init__.py").write_text(
            _init_for("quantx_crypto_adapters.classical", classical), encoding="utf-8"
        )
    if (adapters_root / "pqc").is_dir():
        (adapters_root / "pqc" / "__init__.py").write_text(
            _init_for("quantx_crypto_adapters.pqc", pqc), encoding="utf-8"
        )
    if adapters_root.is_dir():
        (adapters_root / "__init__.py").write_text(
            _init_for("quantx_crypto_adapters", classical + pqc), encoding="utf-8"
        )

    custody = str((config.get("custody", {}) or {}).get("backend", "memory_raw"))
    wallet_root = output_dir / "quantx_wallet"
    if (wallet_root / "backends").is_dir():
        backends = []
        if custody in BACKEND_EXPORTS and custody in CUSTODY_MODULES:
            backends.append(BACKEND_EXPORTS[custody])
        (wallet_root / "backends" / "__init__.py").write_text(
            _init_for("quantx_wallet.backends", backends), encoding="utf-8"
        )
    if wallet_root.is_dir():
        exports = [
            ("quantx_wallet.backup_code_manager", "BackupCodeManager"),
            ("quantx_wallet.device_linker", "DeviceLinker"),
            ("quantx_wallet.key_wallet", "KeyWallet"),
            ("quantx_wallet.vault_metadata", "VaultMetadata"),
            ("quantx_wallet.backends.wallet_backend_interface", "KeyNotExportableError"),
            ("quantx_wallet.backends.wallet_backend_interface", "VaultCorruptionError"),
            ("quantx_wallet.backends.wallet_backend_interface", "WalletBackend"),
        ]
        if custody in BACKEND_EXPORTS:
            exports.append(BACKEND_EXPORTS[custody])
        (wallet_root / "__init__.py").write_text(
            _init_for("quantx_wallet", exports), encoding="utf-8"
        )


def generate_wiring(config: dict[str, Any]) -> str:
    """Frozen wiring module text: the client's choices, no menus (SLICE-3)."""
    algorithms = config.get("algorithms", {}) or {}
    sig = algorithms.get("signature", {}) or {}
    kem = algorithms.get("kem", {}) or {}
    custody = str((config.get("custody", {}) or {}).get("backend", "memory_raw"))
    lines = [
        '"""Frozen slice wiring (factory-generated; do not edit, SLICE-6).',
        "",
        "Choices are frozen at build time. A config naming an unchosen",
        "option fails validation against the narrowed schema (SLICE-4).",
        '"""',
        "",
        "from __future__ import annotations",
        "",
        f"MODE = {str(config.get('mode', 'HYBRID'))!r}",
        f"SIG_CLASSICAL = {sig.get('classical')!r}",
        f"SIG_PQC = {sig.get('pqc')!r}",
        f"KEM_CLASSICAL = {kem.get('classical')!r}",
        f"KEM_PQC = {kem.get('pqc')!r}",
        f"CUSTODY_BACKEND = {custody!r}",
        "",
    ]
    for value in chosen_algorithms(config):
        if value in ADAPTER_EXPORTS:
            module, symbol = ADAPTER_EXPORTS[value]
            lines.append(f"from {module} import {symbol}  # noqa: F401")
    if custody in BACKEND_EXPORTS:
        module, symbol = BACKEND_EXPORTS[custody]
        lines.append(f"from {module} import {symbol}  # noqa: F401")
    lines.append("")
    return "\n".join(lines)


# ---------------------------------------------------------------------------
# Generic slice hygiene (SLICE-2): the delivered tree must not import,
# name, or document unchosen components. These steps run after copying:
# 1. drop copied files belonging to excluded modules,
# 2. prune every __init__.py re-export whose source module is excluded,
# 3. filter the algorithm registry map to chosen algorithms only,
# 4. narrow Layer-0 enum / vault-format vocabularies to chosen values.
# ---------------------------------------------------------------------------

EXCLUDED_MODULE_PREFIXES: dict[str, tuple[str, ...]] = {
    "ed25519": ("quantx_crypto_adapters.classical.ed25519_adapter",),
    "ecdsa-p256": ("quantx_crypto_adapters.classical.ecdsa_p256_adapter",),
    "x25519": ("quantx_crypto_adapters.classical.x25519_adapter",),
    "ml-dsa-65": ("quantx_crypto_adapters.pqc.ml_dsa_65_adapter",),
    "ml-dsa-87": ("quantx_crypto_adapters.pqc.ml_dsa_87_adapter",),
    "ml-kem-768": ("quantx_crypto_adapters.pqc.ml_kem_768_adapter",),
    "ml-kem-1024": ("quantx_crypto_adapters.pqc.ml_kem_1024_adapter",),
    "aws_kms": ("quantx_wallet.backends.aws_kms_backend",),
    "gcp_kms": ("quantx_wallet.backends.gcp_kms_backend",),
    "hsm_pkcs11": ("quantx_wallet.backends.hsm_pkcs11_backend",),
    "os_keychain": ("quantx_wallet.backends.os_keychain_backend",),
    "encrypted_file": ("quantx_wallet.backends.encrypted_file_backend",),
    "redis": ("quantx_core.impls.redis_kv_store",),
    "totp": ("quantx_authenticator.totp_provider",),
    "hotp": ("quantx_authenticator.hotp_provider",),
    "push": ("quantx_authenticator.push_authenticator",),
}

# Enum member -> config algorithm value (algorithm_id.py narrowing).
ENUM_MEMBERS: dict[str, str] = {
    "ED25519": "ed25519",
    "ECDSA_P256": "ecdsa-p256",
    "ML_DSA_65": "ml-dsa-65",
    "ML_DSA_87": "ml-dsa-87",
    "X25519": "x25519",
    "ML_KEM_768": "ml-kem-768",
    "ML_KEM_1024": "ml-kem-1024",
}

# Vault key_format tag -> config algorithm value (vault_metadata.py).
KEY_FORMATS: dict[str, str] = {
    "ed25519-raw-v1": "ed25519",
    "ecdsa-p256-pkcs8-v1": "ecdsa-p256",
    "x25519-raw-v1": "x25519",
    "mldsa65-seed-v1": "ml-dsa-65",
    "mldsa87-seed-v1": "ml-dsa-87",
    "mlkem768-seed-v1": "ml-kem-768",
    "mlkem1024-seed-v1": "ml-kem-1024",
}

# Registry class name -> config algorithm value.
REGISTRY_CLASSES: dict[str, str] = {
    "Ed25519Adapter": "ed25519",
    "EcdsaP256Adapter": "ecdsa-p256",
    "MlDsa65Adapter": "ml-dsa-65",
    "MlDsa87Adapter": "ml-dsa-87",
    "X25519Adapter": "x25519",
    "MlKem768Adapter": "ml-kem-768",
    "MlKem1024Adapter": "ml-kem-1024",
}


def excluded_modules(config: dict[str, Any]) -> set[str]:
    """Dotted modules for every known option the config did not choose."""
    chosen = set(chosen_algorithms(config))
    custody = str((config.get("custody", {}) or {}).get("backend", "memory_raw"))
    state = str((config.get("state", {}) or {}).get("backend", "memory"))
    factors = {str(f) for f in (config.get("second_factor") or [])}
    excluded: set[str] = set()
    for option, modules in EXCLUDED_MODULE_PREFIXES.items():
        if option in ("aws_kms", "gcp_kms", "hsm_pkcs11", "os_keychain", "encrypted_file"):
            if custody != option:
                excluded.update(modules)
        elif option == "redis":
            if state != option:
                excluded.update(modules)
        elif option in ("totp", "hotp", "push"):
            if option not in factors:
                excluded.update(modules)
        elif option not in chosen:
            excluded.update(modules)
    return excluded


def drop_excluded_files(output_dir: Path, excluded: set[str]) -> None:
    """Remove copied files whose dotted module is excluded.

    Run AFTER prune_inits (which reads class names from these files).
    """
    for path in sorted(output_dir.rglob("*.py"), reverse=True):
        parts = list(path.relative_to(output_dir).parts)
        if parts[-1] == "__init__.py":
            continue
        module = ".".join((*parts[:-1], parts[-1][:-3]))
        if module in excluded:
            path.unlink()


def prune_inits(output_dir: Path, excluded: set[str]) -> None:
    """Remove import lines / __all__ names sourced from excluded modules."""
    import re

    for path in sorted(output_dir.rglob("__init__.py")):
        lines = path.read_text(encoding="utf-8").splitlines()
        kept: list[str] = []
        skipping = False
        for line in lines:
            stripped = line.strip()
            if skipping:
                if stripped.startswith("from ") or stripped.startswith("import ") or stripped == "":
                    skipping = False
                else:
                    continue
            match = re.match(r"from\s+([\w.]+)\s+import\s+(.*)", stripped)
            if match and match.group(1) in excluded:
                rest = match.group(2)
                if rest.startswith("(") and not rest.rstrip().endswith(")"):
                    skipping = True
                continue
            kept.append(line)
        text = "\n".join(kept) + "\n"
        # Drop __all__ entries naming excluded symbols.
        symbols: set[str] = set()
        for module in excluded:
            src = output_dir.joinpath(*module.split("."))
            src_py = src.with_suffix(".py")
            if src_py.is_file():
                for cls in re.findall(r"class\s+(\w+)", src_py.read_text(encoding="utf-8")):
                    symbols.add(cls)
        for symbol in symbols:
            text = re.sub(rf'^\s*"{re.escape(symbol)}",?\s*$', "", text, flags=re.MULTILINE)
            text = re.sub(rf"^\s*{re.escape(symbol)},\s*$", "", text, flags=re.MULTILINE)
            text = text.replace(f'"{symbol}", ', "").replace(f', "{symbol}"', "")
            text = re.sub(rf'"{re.escape(symbol)}",\s*', "", text)
            text = re.sub(rf"\b{re.escape(symbol)},\s*", "", text)
        path.write_text(text, encoding="utf-8")


def narrow_vocabularies(output_dir: Path, config: dict[str, Any]) -> None:
    """Narrow algorithm_id enum, vault formats, and the registry map."""
    import re

    chosen = set(chosen_algorithms(config))

    enum_path = output_dir / "quantx_core" / "types" / "algorithm_id.py"
    if enum_path.is_file():
        text = enum_path.read_text(encoding="utf-8")
        for member, alg in ENUM_MEMBERS.items():
            if alg not in chosen:
                text = re.sub(rf"^\s*{member} = .*$\n", "", text, flags=re.MULTILINE)
        # SLH_DSA is reserved-but-blocked upstream (D-006): never deliver it.
        text = re.sub(r"^\s*SLH_DSA = .*$\n", "", text, flags=re.MULTILINE)
        text = text.replace("SLH_DSA is reserved but blocked upstream (D-006); ", "")
        enum_path.write_text(text, encoding="utf-8")

    vault_path = output_dir / "quantx_wallet" / "vault_metadata.py"
    if vault_path.is_file():
        text = vault_path.read_text(encoding="utf-8")
        for tag, alg in KEY_FORMATS.items():
            if alg not in chosen:
                text = text.replace(f'"{tag}",\n        ', "")
                text = text.replace(f'"{tag}", ', "")
        vault_path.write_text(text, encoding="utf-8")

    registry_path = output_dir / "quantx_registry" / "algorithm_registry.py"
    if registry_path.is_file():
        text = registry_path.read_text(encoding="utf-8")
        for cls, alg in REGISTRY_CLASSES.items():
            if alg not in chosen:
                text = re.sub(rf"^.*AlgorithmId\.\w+: {cls},.*$\n", "", text, flags=re.MULTILINE)
                text = re.sub(rf"^from [^\n]* import {cls}\n", "", text, flags=re.MULTILINE)
                text = re.sub(rf"^\s*{cls},\s*$\n", "", text, flags=re.MULTILINE)
        registry_path.write_text(text, encoding="utf-8")


def scrub_shared_references(output_dir: Path, config: dict[str, Any]) -> None:
    """Remove unchosen-option branches/mentions from shared modules.

    The service validator and wiring legitimately know every option in
    the private repo; a delivered slice must not. This factory step
    narrows the *delivered copies only* (SLICE-2/3): custody/state
    vocabularies shrink to the chosen value, the unchosen state branch
    in wiring is dropped, and doc mentions of unchosen second factors
    are removed. The leak check (SLICE-7) then proves the result.
    """
    import re

    chosen = set(chosen_algorithms(config))
    custody = str((config.get("custody", {}) or {}).get("backend", "memory_raw"))
    state = str((config.get("state", {}) or {}).get("backend", "memory"))
    factors = {str(f) for f in (config.get("second_factor") or [])}

    config_path = output_dir / "quantx_service" / "config.py"
    if config_path.is_file():
        text = config_path.read_text(encoding="utf-8")
        # Narrow algorithm vocabularies to the chosen algorithms.
        alg_sets = {
            "PQC_SIGNATURE_ALGORITHMS": {"ml-dsa-65", "ml-dsa-87"},
            "PQC_KEM_ALGORITHMS": {"ml-kem-768", "ml-kem-1024"},
            "CLASSICAL_SIGNATURE_ALGORITHMS": {"ed25519", "ecdsa-p256"},
            "CLASSICAL_KEM_ALGORITHMS": {"x25519"},
        }
        # W3 level comparisons name the high algorithms; when the slice
        # did not choose them, the comparison is against a value the
        # narrowed validator can never see — pin it to the chosen one.
        if "ml-dsa-87" not in chosen:
            text = text.replace('sig_pqc == "ml-dsa-87"', 'sig_pqc == "__slice_high_sig__"')
        if "ml-kem-1024" not in chosen:
            text = text.replace('kem_pqc == "ml-kem-1024"', 'kem_pqc == "__slice_high_kem__"')
        for name, universe in alg_sets.items():
            kept = sorted(universe & chosen)
            body = ", ".join(f'"{value}"' for value in kept)
            text = re.sub(
                rf"{name} = \{{[^}}]*\}}",
                f"{name} = {{{body}}}",
                text,
                count=1,
            )
        # Narrow custody vocabularies to the chosen backend.
        for vocab in ("GATED_CUSTODY_BACKENDS", "SOFTWARE_CUSTODY_BACKENDS"):
            pattern = re.compile(rf"({vocab} = \{{)(.*?)(\}})", re.DOTALL)
            match = pattern.search(text)
            if match:
                members = [m.strip().strip('"') for m in match.group(2).split(",") if m.strip()]
                kept = [m for m in members if m == custody]
                body = "".join(f'    "{m}",\n' for m in kept)
                text = (
                    text[: match.start()]
                    + f"{match.group(1)}\n{body}{match.group(3)}"
                    + text[match.end() :]
                )
        # Drop validator branches for unchosen custody backends.
        text = (
            re.sub(
                r'\s*if custody_backend == "hsm_pkcs11"[^\n]*\n(?:\s*[^\n]*\n)*?(?=\s*if custody_backend in \("aws_kms")',
                "\n" if custody == "hsm_pkcs11" else "",
                text,
                count=1,
            )
            if custody != "hsm_pkcs11"
            else text
        )
        if custody != "hsm_pkcs11":
            text = re.sub(r'\s*"hsm_pkcs11",', "", text)
        if custody not in ("aws_kms", "gcp_kms"):
            text = re.sub(
                r'\s*if custody_backend in \("aws_kms", "gcp_kms"\)[^\n]*\n(?:\s*[^\n]*\n)*?(?=\s*registry = )',
                "\n",
                text,
                count=1,
            )
            text = text.replace('"aws_kms", "gcp_kms"', '"__never__"')
            text = text.replace("aws_kms", "custody-x").replace("gcp_kms", "custody-y")
            text = text.replace("custody-x", "__slice_custody__").replace(
                "custody-y", "__slice_custody2__"
            )
        if custody not in ("hsm_pkcs11", "os_keychain"):
            text = text.replace(
                'custody_backend in ("hsm_pkcs11", "os_keychain")',
                'custody_backend in ("__never__",)',
            )
            text = text.replace("hsm_pkcs11 or os_keychain", "slice custody")
        if custody != "gcp_kms":
            text = re.sub(
                r'\s*# W11: gcp_kms[^\n]*\n\s*if custody_backend == "gcp_kms"[^\n]*\n\s*warnings\.append\([^\n]*\)\n',
                "\n",
                text,
            )
            text = text.replace("gcp_kms", "__slice_custody__")
        if custody != "aws_kms":
            kept_lines: list[str] = []
            skip_block = False
            for line in text.splitlines():
                stripped = line.strip()
                if stripped.startswith("# W12:"):
                    skip_block = True
                    continue
                if skip_block:
                    if (
                        stripped.startswith("#")
                        or stripped.startswith("if custody_backend")
                        or (line.startswith(" ") and stripped)
                    ):
                        if stripped.startswith("return errors"):
                            skip_block = False
                            kept_lines.append(line)
                        continue
                    skip_block = False
                kept_lines.append(line)
            text = "\n".join(kept_lines) + "\n"
            text = re.sub(
                r"\s*# E8 \(retired[^\n]*\n(?:\s*#[^\n]*\n)*\s*aws_pqc_in_use = [^\n]*\n",
                "\n",
                text,
                count=1,
            )
            text = text.replace("aws_kms", "__slice_custody__")
            text = text.replace("ML_DSA_SHAKE_256", "ML-DSA")
        if custody != "hsm_pkcs11":
            text = text.replace("hsm_pkcs11", "__slice_custody__")
        if custody != "os_keychain":
            text = text.replace("os_keychain", "__slice_custody__")
        config_path.write_text(text, encoding="utf-8")

    wiring_path = output_dir / "quantx_service" / "wiring.py"
    if wiring_path.is_file():
        text = wiring_path.read_text(encoding="utf-8")
        if state != "redis":
            text = re.sub(
                r"^from quantx_core\.impls\.redis_kv_store import RedisKVStore\n",
                "",
                text,
                flags=re.MULTILINE,
            )
            text = re.sub(
                r"\s*if state_backend == \"redis\":\n(?:\s*[^\n]*\n)*?(?=\s*elif state_backend == \"memory\":)",
                "\n",
                text,
                count=1,
            )
            text = text.replace("redis_kv_store", "__slice_state__").replace(
                "RedisKVStore", "__SliceState__"
            )
        wiring_path.write_text(text, encoding="utf-8")

    orchestrator = output_dir / "quantx_session" / "session_orchestrator.py"
    if orchestrator.is_file():
        text = orchestrator.read_text(encoding="utf-8")
        if "push" not in factors:
            text = text.replace("TotpProvider/PushAuthenticator", "second-factor providers")
            text = text.replace("PushAuthenticator", "second-factor provider")
            text = text.replace(
                "TOTP/push verification logic itself", "Second-factor verification logic itself"
            )
        if "totp" not in factors:
            text = text.replace("TotpProvider", "second-factor provider")
        orchestrator.write_text(text, encoding="utf-8")
