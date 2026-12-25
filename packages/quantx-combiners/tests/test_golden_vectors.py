"""
Layer: 2 (tests)
Depends on: signature/kem wire formats, combiners, kem_hkdf_binding, Layer-1 adapters.
Implements: S-002 golden-vector suite (V2 Architecture §11).
Outside: Fuzzing (tests/security/) and mode enforcement (signature combiner tests).
Inside: Frozen real-key vectors in golden_vectors.json, generated independently of
QuantX encoders, parsed/verified/decapsulated through the real implementations;
HKDF outputs independently recomputed with `cryptography` (never trusted blindly).

Determinism contract (verified against cryptography 50.0.2):
- Ed25519 signing is deterministic -> byte-exact re-sign allowed.
- ECDSA-P256 and ML-DSA-65 are randomized in this backend -> verify-only.
- X25519 KEM vector uses fixed ephemeral+recipient keys -> deterministic.
- ML-KEM-768 encapsulation is randomized -> frozen ciphertext is decapsulated
  and the derived key independently recomputed; never re-encapsulated.
Vector seeds in golden_vectors.json are TEST-ONLY.
"""

from __future__ import annotations

import json
import struct
from pathlib import Path
from typing import Any

import pytest
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.kdf.hkdf import HKDF
from quantx_combiners.kem import kem_hkdf_binding, kem_wire_format
from quantx_combiners.kem.kem_combiner import KEMCombiner
from quantx_combiners.signature import signature_wire_format
from quantx_combiners.signature.signature_combiner import SignatureCombiner
from quantx_core.exceptions.malformed_input_error import MalformedInputError
from quantx_core.types.mode import Mode
from quantx_crypto_adapters.classical.ecdsa_p256_adapter import EcdsaP256Adapter
from quantx_crypto_adapters.classical.ed25519_adapter import Ed25519Adapter
from quantx_crypto_adapters.classical.x25519_adapter import X25519Adapter
from quantx_crypto_adapters.pqc.ml_dsa_65_adapter import MlDsa65Adapter
from quantx_crypto_adapters.pqc.ml_kem_768_adapter import MlKem768Adapter

VECTORS = json.loads((Path(__file__).parent / "golden_vectors.json").read_text())

_SIG_ADAPTERS: dict[str, Any] = {
    "ed25519": Ed25519Adapter,
    "ecdsa-p256": EcdsaP256Adapter,
    "ml-dsa-65": MlDsa65Adapter,
}
_KEM_PROVIDERS: dict[str, Any] = {
    "x25519": X25519Adapter,
    "ml-kem-768": MlKem768Adapter,
}


def _independent_hkdf(
    shared_secrets: list[bytes], components: list[tuple[str, bytes, bytes]]
) -> bytes:
    """Recompute V2 §7 HKDF from scratch (does not call kem_hkdf_binding)."""
    info = bytearray(b"QuantX-KEM-v1\x00")
    info.append(len(components))
    for alg, pub, ct in components:
        a = alg.encode()
        info += struct.pack(">H", len(a)) + a
        info += struct.pack(">I", len(pub)) + pub
        info += struct.pack(">I", len(ct)) + ct
    return HKDF(algorithm=hashes.SHA256(), length=32, salt=None, info=bytes(info)).derive(
        b"".join(shared_secrets)
    )


# ---------------------------------------------------------------- signatures
@pytest.mark.parametrize("name", sorted(VECTORS["signatures"]))
def test_golden_signature_vector_verifies(name: str) -> None:
    v = VECTORS["signatures"][name]
    wire = bytes.fromhex(v["wire_hex"])
    message = bytes.fromhex(v["message_hex"])
    mode = Mode[v["mode"]]

    # Real parser accepts the frozen bytes and round-trips exactly.
    parsed_mode, components = signature_wire_format.decode(wire)
    assert parsed_mode == mode
    assert [a for a, _ in components] == v["expected_algorithms"]
    assert signature_wire_format.encode(parsed_mode, list(components)) == wire

    # Real combiner verifies (includes D-009 payload + mode enforcement).
    verifiers = {
        alg: _SIG_ADAPTERS[alg](public_key=bytes.fromhex(pub))
        for alg, pub in v["public_keys_hex"].items()
    }
    combiner = SignatureCombiner(
        required_mode=mode,
        role_id=v["role_id"],
        expected_algorithms=v["expected_algorithms"],
        verifiers=verifiers,
    )
    assert combiner.verify(wire, message) is True
    # Cross-role / tampered-message replay must fail (D-009 binding).
    assert combiner.verify(wire, message + b"x") is False
    wrong_role = SignatureCombiner(
        required_mode=mode,
        role_id="role-attacker",
        expected_algorithms=v["expected_algorithms"],
        verifiers=verifiers,
    )
    assert wrong_role.verify(wire, message) is False


def test_golden_ed25519_vector_is_byte_exact() -> None:
    """Ed25519 is deterministic: the frozen signature must re-derive exactly."""
    v = VECTORS["signatures"]["classical_ed25519"]
    signer = Ed25519Adapter(private_key=bytes(range(32)))  # test-only seed
    assert (
        signer.sign(bytes.fromhex(v["signed_payload_hex"])).hex()
        == dict(signature_wire_format.decode(bytes.fromhex(v["wire_hex"]))[1])["ed25519"].hex()
    )


# ----------------------------------------------------------------------- KEM
@pytest.mark.parametrize("name", sorted(VECTORS["kem"]))
def test_golden_kem_vector_decapsulates(name: str) -> None:
    v = VECTORS["kem"][name]
    wire = bytes.fromhex(v["wire_hex"])
    mode = Mode[v["mode"]]

    parsed_mode, components = kem_wire_format.decode(wire)
    assert parsed_mode == mode
    assert [a for a, _, _ in components] == v["expected_algorithms"]
    assert kem_wire_format.encode(parsed_mode, list(components)) == wire

    providers = {alg: _KEM_PROVIDERS[alg]() for alg in v["expected_algorithms"]}
    combiner = KEMCombiner(
        required_mode=mode,
        expected_algorithms=v["expected_algorithms"],
        providers=providers,
    )
    private_keys = {alg: bytes.fromhex(k) for alg, k in v["private_keys_hex"].items()}
    derived = combiner.decapsulate(wire, private_keys)
    assert derived.hex() == v["expected_derived_hex"]
    assert len(derived) == 32

    # Independent HKDF recomputation from the decapsulated component secrets.
    secrets = [bytes.fromhex(v["component_shared_secrets_hex"][a]) for a, _, _ in components]
    assert _independent_hkdf(secrets, list(components)).hex() == v["expected_derived_hex"]


# ---------------------------------------------------------------------- HKDF
def test_golden_hkdf_vectors_independently_recomputed() -> None:
    for name in ("one_component_smoke", "two_components"):
        v = VECTORS["hkdf"][name]
        secrets = [bytes.fromhex(s) for s in v["shared_secrets_hex"]]
        components = [
            (
                c["algorithm_id"],
                bytes.fromhex(c["public_key_hex"]),
                bytes.fromhex(c["ciphertext_hex"]),
            )
            for c in v["components"]
        ]
        assert kem_hkdf_binding.derive(secrets, components).hex() == v["expected_hex"]
        assert _independent_hkdf(secrets, components).hex() == v["expected_hex"]
    # Normative V2 §11 smoke value, pinned independently of the JSON file.
    assert VECTORS["hkdf"]["one_component_smoke"]["expected_hex"] == (
        "eb43f2e06a96f73985f6094525595cc8a68e8036352724ddc54e516e2963e025"
    )


def test_golden_hkdf_substitution_and_order_sensitivity() -> None:
    v = VECTORS["hkdf"]["one_component_smoke"]
    secret = bytes.fromhex(v["shared_secrets_hex"][0])
    comp = v["components"][0]
    base = (
        comp["algorithm_id"],
        bytes.fromhex(comp["public_key_hex"]),
        bytes.fromhex(comp["ciphertext_hex"]),
    )
    sub = VECTORS["hkdf"]["substitution_sensitivity"]
    ct_sub = (base[0], base[1], bytes.fromhex("010204"))
    pub_sub = (base[0], bytes.fromhex("aabc"), base[2])
    assert kem_hkdf_binding.derive([secret], [ct_sub]).hex() == sub["ct_substituted_expected_hex"]
    assert (
        kem_hkdf_binding.derive([secret], [pub_sub]).hex() == sub["pubkey_substituted_expected_hex"]
    )
    assert sub["ct_substituted_expected_hex"] != sub["base_expected_hex"]
    assert sub["pubkey_substituted_expected_hex"] != sub["base_expected_hex"]
    # Registry-order reversal changes the derived key (two-component case).
    two = VECTORS["hkdf"]["two_components"]
    secrets = [bytes.fromhex(s) for s in two["shared_secrets_hex"]]
    comps = [
        (c["algorithm_id"], bytes.fromhex(c["public_key_hex"]), bytes.fromhex(c["ciphertext_hex"]))
        for c in two["components"]
    ]
    assert kem_hkdf_binding.derive(secrets[::-1], comps[::-1]).hex() == (
        sub["reversed_two_component_expected_hex"]
    )
    assert sub["reversed_two_component_expected_hex"] != two["expected_hex"]


# ------------------------------------------------------- malformed vectors
def _sig_comp(alg: bytes, sig: bytes) -> bytes:
    return struct.pack(">H", len(alg)) + alg + struct.pack(">I", len(sig)) + sig


def _kem_comp(alg: bytes, pub: bytes, ct: bytes) -> bytes:
    return (
        struct.pack(">H", len(alg))
        + alg
        + struct.pack(">I", len(pub))
        + pub
        + struct.pack(">I", len(ct))
        + ct
    )


SIG_MALFORMED: dict[str, bytes] = {
    "bad_version": b"\x02\x03\x01" + _sig_comp(b"ed25519", b"aa"),
    "unknown_mode": b"\x01\x09\x01" + _sig_comp(b"ed25519", b"aa"),
    "count_mismatch_hybrid_1": b"\x01\x01\x01" + _sig_comp(b"ed25519", b"aa"),
    "count_mismatch_classical_2": b"\x01\x03\x02"
    + _sig_comp(b"ed25519", b"aa")
    + _sig_comp(b"ecdsa-p256", b"bb"),
    "alg_len_zero": b"\x01\x03\x01" + struct.pack(">H", 0) + struct.pack(">I", 1) + b"a",
    "alg_len_too_long": b"\x01\x03\x01"
    + struct.pack(">H", 65)
    + b"a" * 65
    + struct.pack(">I", 1)
    + b"b",
    "alg_invalid_utf8": b"\x01\x03\x01" + _sig_comp(b"\xff\xfe", b"aa"),
    "alg_uppercase": b"\x01\x03\x01" + _sig_comp(b"Ed25519", b"aa"),
    "sig_len_zero": b"\x01\x03\x01" + _sig_comp(b"ed25519", b""),
    "sig_len_oversized": b"\x01\x03\x01"
    + struct.pack(">H", 7)
    + b"ed25519"
    + struct.pack(">I", 1_048_577),
    "sig_truncated": b"\x01\x03\x01"
    + struct.pack(">H", 7)
    + b"ed25519"
    + struct.pack(">I", 5)
    + b"aa",
    "duplicate_algorithm": b"\x01\x01\x02"
    + _sig_comp(b"ed25519", b"aa")
    + _sig_comp(b"ed25519", b"bb"),
    "trailing_bytes": b"\x01\x03\x01" + _sig_comp(b"ed25519", b"aa") + b"\xff",
    "truncated_header": b"\x01\x03",
    "empty_input": b"",
}

KEM_MALFORMED: dict[str, bytes] = {
    "bad_version": b"\x02\x03\x01" + _kem_comp(b"x25519", b"aa", b"bb"),
    "unknown_mode": b"\x01\x09\x01" + _kem_comp(b"x25519", b"aa", b"bb"),
    "count_mismatch_hybrid_1": b"\x01\x01\x01" + _kem_comp(b"x25519", b"aa", b"bb"),
    "alg_len_zero": b"\x01\x03\x01" + struct.pack(">H", 0),
    "alg_invalid_utf8": b"\x01\x03\x01" + _kem_comp(b"\xff\xfe", b"aa", b"bb"),
    "alg_uppercase": b"\x01\x03\x01" + _kem_comp(b"X25519", b"aa", b"bb"),
    "pubkey_len_zero": b"\x01\x03\x01" + _kem_comp(b"x25519", b"", b"bb"),
    "ciphertext_len_zero": b"\x01\x03\x01" + _kem_comp(b"x25519", b"aa", b""),
    "pubkey_oversized": b"\x01\x03\x01"
    + struct.pack(">H", 6)
    + b"x25519"
    + struct.pack(">I", 1_048_577),
    "ciphertext_truncated": b"\x01\x03\x01"
    + struct.pack(">H", 6)
    + b"x25519"
    + struct.pack(">I", 2)
    + b"aa"
    + struct.pack(">I", 5)
    + b"bb",
    "duplicate_algorithm": b"\x01\x01\x02"
    + _kem_comp(b"x25519", b"aa", b"bb")
    + _kem_comp(b"x25519", b"cc", b"dd"),
    "trailing_bytes": b"\x01\x03\x01" + _kem_comp(b"x25519", b"aa", b"bb") + b"\xff",
    "truncated_header": b"\x01",
    "empty_input": b"",
}


@pytest.mark.parametrize("raw", SIG_MALFORMED.values(), ids=list(SIG_MALFORMED))
def test_golden_signature_malformed_vectors_rejected(raw: bytes) -> None:
    with pytest.raises(MalformedInputError):
        signature_wire_format.decode(raw)


@pytest.mark.parametrize("raw", KEM_MALFORMED.values(), ids=list(KEM_MALFORMED))
def test_golden_kem_malformed_vectors_rejected(raw: bytes) -> None:
    with pytest.raises(MalformedInputError):
        kem_wire_format.decode(raw)
