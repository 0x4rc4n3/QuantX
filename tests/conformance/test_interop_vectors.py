"""
S-002 interoperability leg (Step 7)
Depends on: tests/conformance/independent_crypto.py (stdlib-only second
implementation), frozen golden_vectors.json (Step 4).
Implements: Cross-implementation verification of the frozen QuantX vectors:
- Ed25519 classical + hybrid legs verified by the from-scratch RFC 8032
  verifier over the D-009 signed payload (no `cryptography` in this path);
- HKDF-SHA256 known-answers reproduced by the hand-rolled RFC 5869 HKDF
  over the independently re-encoded V2 §7 info;
- KEM container bytes parsed by a struct-only independent parser.
Outside: ML-DSA/ML-KEM interoperability — no second pure-Python FIPS 204/203
implementation is attempted; those legs remain single-implementation until an
independent library is available (stated honestly, not papered over).
Inside: Independent parsing/verification only; QuantX parsers are exercised
by the Step-4 golden-vector suite.
Security notes: TEST-ONLY. The independent verifier is not constant-time.
"""

from __future__ import annotations

import json
import struct
from pathlib import Path
from typing import Any

import pytest
from quantx_combiners.signature import signature_wire_format
from quantx_core.types.mode import Mode

from tests.conformance.independent_crypto import (
    ed25519_verify,
    hkdf_sha256,
    quantx_hkdf_info,
)

VECTORS: dict[str, Any] = json.loads(
    (
        Path(__file__).resolve().parents[2] / "packages/quantx-combiners/tests/golden_vectors.json"
    ).read_text()
)


def _independent_sig_parse(wire: bytes) -> tuple[int, list[tuple[str, bytes]]]:
    """Struct-only V2 §5 parser (no QuantX code)."""
    version, mode_byte, count = wire[0], wire[1], wire[2]
    assert version == 1 and mode_byte in (1, 2, 3)
    offset = 3
    comps: list[tuple[str, bytes]] = []
    for _ in range(count):
        (alen,) = struct.unpack(">H", wire[offset : offset + 2])
        offset += 2
        alg = wire[offset : offset + alen].decode()
        offset += alen
        (slen,) = struct.unpack(">I", wire[offset : offset + 4])
        offset += 4
        comps.append((alg, wire[offset : offset + slen]))
        offset += slen
    assert offset == len(wire)
    return mode_byte, comps


def _independent_kem_parse(wire: bytes) -> list[tuple[str, bytes, bytes]]:
    """Struct-only V2 §6 parser (no QuantX code)."""
    count = wire[2]
    offset = 3
    comps: list[tuple[str, bytes, bytes]] = []
    for _ in range(count):
        (alen,) = struct.unpack(">H", wire[offset : offset + 2])
        offset += 2
        alg = wire[offset : offset + alen].decode()
        offset += alen
        (plen,) = struct.unpack(">I", wire[offset : offset + 4])
        offset += 4
        pub = wire[offset : offset + plen]
        offset += plen
        (clen,) = struct.unpack(">I", wire[offset : offset + 4])
        offset += 4
        ct = wire[offset : offset + clen]
        offset += clen
        comps.append((alg, pub, ct))
    assert offset == len(wire)
    return comps


@pytest.mark.parametrize("name", ["classical_ed25519", "hybrid_ed25519_ml_dsa_65"])
def test_independent_ed25519_verifies_frozen_vectors(name: str) -> None:
    v = VECTORS["signatures"][name]
    wire = bytes.fromhex(v["wire_hex"])
    payload = bytes.fromhex(v["signed_payload_hex"])
    pub = bytes.fromhex(v["public_keys_hex"]["ed25519"])

    _, comps = _independent_sig_parse(wire)
    ed_sig = dict(comps)["ed25519"]
    assert ed25519_verify(pub, payload, ed_sig) is True
    assert ed25519_verify(pub, payload + b"x", ed_sig) is False  # tamper rejected
    # Cross-check: QuantX parser agrees on component identity/order.
    q_mode, q_comps = signature_wire_format.decode(wire)
    assert q_mode == Mode[v["mode"]]
    assert [a for a, _ in q_comps] == [a for a, _ in comps]


def test_independent_hkdf_reproduces_all_known_answers() -> None:
    for case in ("one_component_smoke", "two_components"):
        v = VECTORS["hkdf"][case]
        ikm = b"".join(bytes.fromhex(s) for s in v["shared_secrets_hex"])
        comps = [
            (
                c["algorithm_id"],
                bytes.fromhex(c["public_key_hex"]),
                bytes.fromhex(c["ciphertext_hex"]),
            )
            for c in v["components"]
        ]
        derived = hkdf_sha256(ikm, quantx_hkdf_info(comps), 32, salt=None)
        assert derived.hex() == v["expected_hex"]
    sub = VECTORS["hkdf"]["substitution_sensitivity"]
    v1 = VECTORS["hkdf"]["one_component_smoke"]
    secret = bytes.fromhex(v1["shared_secrets_hex"][0])
    c0 = v1["components"][0]
    ct_sub = [(c0["algorithm_id"], bytes.fromhex(c0["public_key_hex"]), bytes.fromhex("010204"))]
    assert hkdf_sha256(secret, quantx_hkdf_info(ct_sub)).hex() == sub["ct_substituted_expected_hex"]


@pytest.mark.parametrize("name", ["classical_x25519", "pqc_ml_kem_768", "hybrid_x25519_ml_kem_768"])
def test_independent_kem_container_parse_and_hkdf(name: str) -> None:
    v = VECTORS["kem"][name]
    wire = bytes.fromhex(v["wire_hex"])
    comps = _independent_kem_parse(wire)
    assert [a for a, _, _ in comps] == v["expected_algorithms"]
    ikm = b"".join(bytes.fromhex(v["component_shared_secrets_hex"][a]) for a, _, _ in comps)
    derived = hkdf_sha256(ikm, quantx_hkdf_info(comps), 32, salt=None)
    assert derived.hex() == v["expected_derived_hex"]


def test_independent_verifier_rejects_forged_signature() -> None:
    v = VECTORS["signatures"]["classical_ed25519"]
    wire = bytes.fromhex(v["wire_hex"])
    payload = bytes.fromhex(v["signed_payload_hex"])
    pub = bytes.fromhex(v["public_keys_hex"]["ed25519"])
    _, comps = _independent_sig_parse(wire)
    forged = bytearray(dict(comps)["ed25519"])
    forged[10] ^= 0xFF
    assert ed25519_verify(pub, payload, bytes(forged)) is False
