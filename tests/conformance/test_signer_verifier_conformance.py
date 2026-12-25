"""
Layer: 1 conformance via Layer-0 interfaces (S-015 / D-014)
Depends on: quantx_core Signer/Verifier/KEMProvider, quantx-crypto-adapters.
Implements: For EVERY shipped adapter: generate_keypair -> sign/encapsulate ->
verify/decapsulate round-trip; verify() never raises and fails closed (FR-0.1);
decapsulate() fails closed on malformed input; wrong-key/wrong-message rejected.
Outside: Combiner/wire behavior (quantx-combiners tests + golden vectors).
Inside: Interface-level contract checks parametrized over all adapters.
Security notes: SLH-DSA is intentionally absent (D-006 upstream-blocked) — this
suite asserts its absence stays explicit rather than silently skipped.
"""

from __future__ import annotations

from typing import Any

import pytest
from quantx_core.interfaces.kem_provider import KEMProvider
from quantx_core.interfaces.signer import Signer
from quantx_core.interfaces.verifier import Verifier
from quantx_crypto_adapters.classical.ecdsa_p256_adapter import EcdsaP256Adapter
from quantx_crypto_adapters.classical.ed25519_adapter import Ed25519Adapter
from quantx_crypto_adapters.classical.x25519_adapter import X25519Adapter
from quantx_crypto_adapters.pqc.ml_dsa_65_adapter import MlDsa65Adapter
from quantx_crypto_adapters.pqc.ml_dsa_87_adapter import MlDsa87Adapter
from quantx_crypto_adapters.pqc.ml_kem_768_adapter import MlKem768Adapter
from quantx_crypto_adapters.pqc.ml_kem_1024_adapter import MlKem1024Adapter

SIGNERS: dict[str, Any] = {
    "ed25519": Ed25519Adapter,
    "ecdsa-p256": EcdsaP256Adapter,
    "ml-dsa-65": MlDsa65Adapter,
    "ml-dsa-87": MlDsa87Adapter,
}
KEMS: dict[str, Any] = {
    "x25519": X25519Adapter,
    "ml-kem-768": MlKem768Adapter,
    "ml-kem-1024": MlKem1024Adapter,
}
MESSAGE = b"conformance-message"


@pytest.mark.parametrize("name", sorted(SIGNERS))
def test_signer_verifier_conformance(name: str) -> None:
    cls = SIGNERS[name]
    priv, pub = cls.generate_keypair()
    signer: Signer = cls(private_key=priv)
    verifier: Verifier = cls(public_key=pub)
    assert isinstance(signer, Signer) and isinstance(verifier, Verifier)

    sig = signer.sign(MESSAGE)
    assert isinstance(sig, bytes) and len(sig) > 0
    assert verifier.verify(MESSAGE, sig) is True
    assert verifier.verify(MESSAGE + b"x", sig) is False  # wrong message

    _, other_pub = cls.generate_keypair()
    assert cls(public_key=other_pub).verify(MESSAGE, sig) is False  # wrong key

    # FR-0.1: verify never raises on malformed signatures — always False.
    for bad in (b"", b"\x00" * 8, sig[:-1], sig + b"\x00"):
        assert verifier.verify(MESSAGE, bad) is False


@pytest.mark.parametrize("name", sorted(KEMS))
def test_kem_provider_conformance(name: str) -> None:
    cls = KEMS[name]
    priv, pub = cls.generate_keypair()
    provider: KEMProvider = cls()
    assert isinstance(provider, KEMProvider)

    ciphertext, secret = provider.encapsulate(pub)
    assert len(ciphertext) > 0 and len(secret) == 32
    assert provider.decapsulate(ciphertext, priv) == secret

    # Fail-closed decapsulation: malformed/short inputs return b"" (never raise,
    # never return a usable secret). ML-KEM implicit rejection may return a
    # pseudorandom secret for altered valid-length ciphertexts (FIPS 203), so
    # only length-malformed cases are asserted here; substitution safety is
    # enforced at the combiner/HKDF layer (SR-7, golden vectors).
    assert provider.decapsulate(b"", priv) == b""
    assert provider.decapsulate(ciphertext, b"") == b""
    assert provider.decapsulate(ciphertext[:-1], priv) == b""


def test_slh_dsa_absent_by_design() -> None:
    """D-006: no SLH-DSA adapter ships until pyca provides it — fail loud, not silent."""
    import quantx_crypto_adapters.pqc as pqc_pkg

    assert not hasattr(pqc_pkg, "SlhDsaAdapter")
