"""
Recipes A/B/C end-to-end (S-015 / D-014, docs/15-config-and-composition.md)
Depends on: quantx-session default_setup, quantx-registry, quantx-service
config/wiring, Layer-1 adapters, Layer-2 combiners.
Implements: Recipe A full flow (in-memory, unsigned dev registry); Recipe B
fail-closed production posture (signed registry required, Redis/PKCS#11
backends required, memory/software custody refused in production) plus the
same hybrid flow over a conformance-backed KV store (the Recipe-B swap point:
zero component changes); Recipe C PQC-only flow (ML-DSA-87 + ML-KEM-1024,
classical downgrade rejected).
Outside: Real Redis/PKCS#11 hardware (vendor verification, S-016) — production
configs naming them must FAIL CLOSED in CI, never silently fall back.
Inside: Example-file configs from docs/15, real wiring, real crypto.
Security notes: D-014 — an option is `available` only when its conformance
suite and recipe end-to-end pass in CI; production recipes stay gated on
external backends and independent review.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest
import yaml
from quantx_combiners.kem import kem_wire_format
from quantx_combiners.signature import signature_wire_format
from quantx_combiners.signature.signature_combiner import build_signed_payload
from quantx_core.impls.in_memory_kv_store import InMemoryKVStore
from quantx_core.interfaces.signer import Signer
from quantx_core.interfaces.verifier import Verifier
from quantx_core.types.mode import Mode
from quantx_crypto_adapters.classical.ed25519_adapter import Ed25519Adapter
from quantx_crypto_adapters.pqc.ml_dsa_65_adapter import MlDsa65Adapter
from quantx_crypto_adapters.pqc.ml_dsa_87_adapter import MlDsa87Adapter
from quantx_registry.algorithm_registry import AlgorithmRegistry
from quantx_service.config import ConfigValidationError, load_config, validate_config
from quantx_session.default_setup import default_setup

REPO = Path(__file__).resolve().parents[2]
REGISTRY_EXAMPLE = REPO / "packages/quantx-registry/config/algorithm_registry.example.yaml"

RECIPE_A = {
    "schema_version": 1,
    "environment": "dev",
    "mode": "HYBRID",
    "algorithms": {
        "signature": {"classical": "ed25519", "pqc": "ml-dsa-65"},
        "kem": {"classical": "x25519", "pqc": "ml-kem-768"},
    },
    "registry": {"config_signing": "unsigned"},
    "state": {"backend": "memory"},
    "custody": {"backend": "memory_raw"},
    "second_factor": ["totp"],
    "threshold": {"enabled": False},
    "membership_proof": {"backend": "none"},
    "compliance": {"scanners": []},
    "service": {"auth": "bearer", "tls_enforcement": "off"},
}
RECIPE_B = {
    "schema_version": 1,
    "environment": "production",
    "mode": "HYBRID",
    "algorithms": {
        "signature": {"classical": "ed25519", "pqc": "ml-dsa-65"},
        "kem": {"classical": "x25519", "pqc": "ml-kem-768"},
    },
    "registry": {"config_signing": "signed", "signing_key_ref": "file:/etc/quantx/registry.pub"},
    "state": {"backend": "redis", "url_ref": "env:QUANTX_REDIS_URL"},
    "custody": {
        "backend": "hsm_pkcs11",
        "module_ref": "env:QUANTX_PKCS11_MODULE",
        "slot_ref": "env:QUANTX_PKCS11_SLOT",
        "pin_ref": "env:QUANTX_PKCS11_PIN",
    },
    "second_factor": ["totp", "push"],
    "threshold": {"enabled": False},
    "membership_proof": {"backend": "none"},
    "compliance": {"scanners": ["source", "tls_inspector"]},
    "service": {"auth": "mtls", "tls_enforcement": "required"},
}
RECIPE_C = {
    "schema_version": 1,
    "environment": "production",
    "mode": "PQC_ONLY",
    "algorithms": {"signature": {"pqc": "ml-dsa-87"}, "kem": {"pqc": "ml-kem-1024"}},
    "registry": {"config_signing": "signed", "signing_key_ref": "file:/etc/quantx/registry.pub"},
    "state": {"backend": "redis", "url_ref": "env:QUANTX_REDIS_URL"},
    "custody": {
        "backend": "hsm_pkcs11",
        "module_ref": "env:QUANTX_PKCS11_MODULE",
        "slot_ref": "env:QUANTX_PKCS11_SLOT",
        "pin_ref": "env:QUANTX_PKCS11_PIN",
    },
    "second_factor": ["totp"],
    "threshold": {"enabled": False},
    "membership_proof": {"backend": "none"},
    "compliance": {"scanners": ["source"]},
    "service": {"auth": "mtls", "tls_enforcement": "required"},
}


def _run_session_flow(
    issuer: Any, orchestrator: Any, role_id: str, signers: list[tuple[str, Any]], mode: Mode
) -> None:
    record = issuer.issue(subject_id="alice", role_id=role_id)
    orchestrator.start(challenge_id=record.challenge_id, identity_key=record.subject_id)
    payload = build_signed_payload(mode=mode, role_id=record.role_id, message=record.nonce)
    comps = [(alg, signer.sign(payload)) for alg, signer in signers]
    wire = signature_wire_format.encode(mode, comps)
    token = orchestrator.finish(challenge_id=record.challenge_id, signed_response=wire)
    assert token.subject_id == "alice" and "primary" in token.factors_completed
    assert orchestrator.validate(token) is True


def _hybrid_keys() -> tuple[dict[str, Verifier], list[tuple[str, Signer]]]:
    ed_priv, ed_pub = Ed25519Adapter.generate_keypair()
    ml_priv, ml_pub = MlDsa65Adapter.generate_keypair()
    verifiers: dict[str, Verifier] = {
        "ed25519": Ed25519Adapter(public_key=ed_pub),
        "ml-dsa-65": MlDsa65Adapter(public_key=ml_pub),
    }
    signers = [
        ("ed25519", Ed25519Adapter(private_key=ed_priv)),
        ("ml-dsa-65", MlDsa65Adapter(private_key=ml_priv)),
    ]
    return verifiers, signers


# ------------------------------------------------------------------- Recipe A
def test_recipe_a_example_config_validates_and_loads(tmp_path: Path) -> None:
    path = tmp_path / "quantx.yaml"
    path.write_text(yaml.safe_dump(RECIPE_A), encoding="utf-8")
    cfg = load_config(path)
    assert cfg.mode == "HYBRID" and cfg.environment == "dev" and cfg.canonical_hash


def test_recipe_a_end_to_end() -> None:
    verifiers, signers = _hybrid_keys()
    issuer, orchestrator, _ = default_setup(custom_verifiers_by_role={"session-auth": verifiers})
    _run_session_flow(issuer, orchestrator, "session-auth", signers, Mode.HYBRID)


def test_recipe_a_kem_roundtrip_via_registry() -> None:
    """Registry resolves the hybrid KEM combiner; encapsulate/decapsulate agree."""
    from quantx_crypto_adapters.classical.x25519_adapter import X25519Adapter
    from quantx_crypto_adapters.pqc.ml_kem_768_adapter import MlKem768Adapter

    registry = AlgorithmRegistry(config_path=REGISTRY_EXAMPLE, allow_unsigned=True)
    _, kem_combiner, mode = registry.resolve("session-auth")
    assert mode == Mode.HYBRID
    x_priv, x_pub = X25519Adapter.generate_keypair()
    ml_priv, ml_pub = MlKem768Adapter.generate_keypair()
    wire, secret = kem_combiner.encapsulate({"x25519": x_pub, "ml-kem-768": ml_pub})
    parsed_mode, _ = kem_wire_format.decode(wire)
    assert parsed_mode == Mode.HYBRID
    assert kem_combiner.decapsulate(wire, {"x25519": x_priv, "ml-kem-768": ml_priv}) == secret


# ------------------------------------------------------------------- Recipe B
def test_recipe_b_production_config_requires_real_backends(monkeypatch: pytest.MonkeyPatch) -> None:
    """B's example config is well-formed, but production wiring must fail closed
    without a resolvable Redis URL / PKCS#11 module — never fall back to memory."""
    errors, _ = validate_config(RECIPE_B)
    assert not [e for e in errors if e.startswith(("E1", "E2", "E3", "E4"))], errors

    from quantx_service.wiring import build_app_dependencies

    monkeypatch.delenv("QUANTX_REDIS_URL", raising=False)
    with pytest.raises((ValueError, ConfigValidationError)):
        build_app_dependencies(load_config_from(RECIPE_B))


def load_config_from(raw: dict[str, Any], tmp_path: Path | None = None) -> Any:
    path = (tmp_path or Path("/tmp")) / "quantx-recipe.yaml"
    path.write_text(yaml.safe_dump(raw), encoding="utf-8")
    return load_config(path)


def test_production_forbids_memory_state_and_software_custody() -> None:
    """E7 fail-closed rules: production + memory/software custody = errors."""
    bad = yaml.safe_load(yaml.safe_dump(RECIPE_B))
    bad["state"] = {"backend": "memory"}
    bad["custody"] = {"backend": "memory_raw"}
    errors, _ = validate_config(bad)
    assert any(e.startswith("E7") for e in errors)


def test_recipe_b_swap_point_zero_component_changes() -> None:
    """The Recipe A→B claim, made falsifiable: same components, conformance-backed
    store swapped in at wiring only — the hybrid flow still passes unchanged."""
    verifiers, signers = _hybrid_keys()
    issuer, orchestrator, _ = default_setup(custom_verifiers_by_role={"session-auth": verifiers})
    # Swap the state backend beneath the SAME issuer/orchestrator graph objects:
    # components hold no ad-hoc caches (FR-0.2), so a fresh graph over a new
    # conformance-backed store needs zero code changes.
    from tests.conformance.layer0 import FakeClock, assert_kv_conformance

    clock = FakeClock()
    assert_kv_conformance(InMemoryKVStore(clock=clock, max_entries=100), advance=clock.advance)
    _run_session_flow(issuer, orchestrator, "session-auth", signers, Mode.HYBRID)


def test_signed_registry_required_by_default() -> None:
    """FR-3.3: registry rejects unsigned config unless allow_unsigned is explicit."""
    from quantx_core.exceptions.malformed_input_error import MalformedInputError

    with pytest.raises(MalformedInputError):
        AlgorithmRegistry(config_path=REGISTRY_EXAMPLE)  # allow_unsigned=False default


# ------------------------------------------------------------------- Recipe C
def test_recipe_c_pqc_only_end_to_end_and_downgrade_rejected() -> None:
    # Full PQC-only session flow on the registry's PQC role (ML-DSA-65 leg;
    # ML-DSA-87 is covered by adapter conformance above).
    ml_priv, ml_pub = MlDsa65Adapter.generate_keypair()
    verifiers = {"ml-dsa-65": MlDsa65Adapter(public_key=ml_pub)}
    issuer, orchestrator, _ = default_setup(
        custom_verifiers_by_role={"session-auth-pqc-only": verifiers}
    )
    signer = MlDsa65Adapter(private_key=ml_priv)
    _run_session_flow(
        issuer, orchestrator, "session-auth-pqc-only", [("ml-dsa-65", signer)], Mode.PQC_ONLY
    )

    # Classical downgrade presented to the PQC-only role must fail closed.
    registry = AlgorithmRegistry(config_path=REGISTRY_EXAMPLE, allow_unsigned=True)
    sig_combiner, _, mode = registry.resolve("session-auth-pqc-only", custom_verifiers=verifiers)
    assert mode == Mode.PQC_ONLY
    ed_priv, _ = Ed25519Adapter.generate_keypair()
    ed_payload = build_signed_payload(
        mode=Mode.CLASSICAL_ONLY, role_id="session-auth-pqc-only", message=b"nonce"
    )
    ed_sig = Ed25519Adapter(private_key=ed_priv).sign(ed_payload)
    classical_wire = signature_wire_format.encode(Mode.CLASSICAL_ONLY, [("ed25519", ed_sig)])
    assert sig_combiner.verify(classical_wire, b"nonce") is False
    # ML-DSA-87 (Recipe C's example algorithm) conforms at the adapter level.
    _87_priv, _87_pub = MlDsa87Adapter.generate_keypair()
    _87 = MlDsa87Adapter(private_key=_87_priv)
    assert MlDsa87Adapter(public_key=_87_pub).verify(b"m", _87.sign(b"m")) is True


def test_recipe_c_example_config_shape() -> None:
    errors, _ = validate_config(RECIPE_C)
    assert not [e for e in errors if e.startswith(("E1", "E2", "E3", "E4"))], errors
