"""Unit tests for AwsKmsBackend.

Layer: 6
Depends on: quantx_core.exceptions.backend_unavailable_error.BackendUnavailableError, quantx_wallet.backends.aws_kms_backend.AwsKmsBackend, quantx_wallet.backends.wallet_backend_interface.KeyNotExportableError
Implements: Pytest tests validating AWS KMS custody backend behavior
Outside: Real network AWS infrastructure (real-account proof remains S-016 pending; fakes prove API shape only, D-014)
Inside: Key generation (classical + ML-DSA + ML-KEM specs), resident ML-DSA signing with ML_DSA_SHAKE_256, ML-KEM encapsulate/decapsulate, fail-closed refusals, and non-exportability checks
Security notes: Confirms D-008: keys are resident and never exportable; unknown/unsupported algorithms and unregistered KEM keys fail closed.
"""

from __future__ import annotations

import pytest
from quantx_core.exceptions.backend_unavailable_error import BackendUnavailableError
from quantx_wallet.backends.aws_kms_backend import AwsKmsBackend
from quantx_wallet.backends.wallet_backend_interface import KeyNotExportableError
from wallet_mocks import MockAwsKmsClient


def test_aws_kms_backend_lifecycle() -> None:
    client = MockAwsKmsClient()
    backend = AwsKmsBackend(kms_client=client)

    pub_bytes = backend.generate("aws-key-1", "ecdsa-p256")
    assert pub_bytes == b"mock-aws-kms-public-key"
    # Legacy classical creation: no KeySpec/KeyUsage forced.
    assert client.create_key_calls[0].get("KeySpec") is None

    signer = backend.signer_for("aws-key-1")
    sig = signer.sign(b"payload")
    assert sig == b"mock-aws-kms-signature"
    assert client.sign_calls[0]["SigningAlgorithm"] == "RSASSA_PSS_SHA_256"

    # Raw key export is prohibited (D-008)
    with pytest.raises(KeyNotExportableError):
        backend.retrieve("aws-key-1")


@pytest.mark.parametrize(
    ("algorithm", "key_spec"),
    [("ml-dsa-65", "ML_DSA_65"), ("ml-dsa-87", "ML_DSA_87")],
)
def test_aws_kms_ml_dsa_generation_and_signing(algorithm: str, key_spec: str) -> None:
    client = MockAwsKmsClient()
    backend = AwsKmsBackend(kms_client=client)

    backend.generate("pqc-sig-1", algorithm)
    call = client.create_key_calls[0]
    assert call["KeySpec"] == key_spec
    assert call["KeyUsage"] == "SIGN_VERIFY"

    signer = backend.signer_for("pqc-sig-1")
    assert getattr(signer, "algorithm") == algorithm
    signer.sign(b"payload")
    assert client.sign_calls[0]["SigningAlgorithm"] == "ML_DSA_SHAKE_256"
    assert client.sign_calls[0]["MessageType"] == "RAW"


@pytest.mark.parametrize(
    ("algorithm", "key_spec"),
    [("ml-kem-768", "ML_KEM_768"), ("ml-kem-1024", "ML_KEM_1024")],
)
def test_aws_kms_ml_kem_generation_encapsulate_decapsulate(algorithm: str, key_spec: str) -> None:
    client = MockAwsKmsClient()
    backend = AwsKmsBackend(kms_client=client)

    backend.generate("pqc-kem-1", algorithm)
    call = client.create_key_calls[0]
    assert call["KeySpec"] == key_spec
    assert call["KeyUsage"] == "ENCAPSULATE_DECAPSULATE"

    encapsulate = backend.encapsulate_for("pqc-kem-1")
    ciphertext, shared_secret = encapsulate()
    assert ciphertext == b"mock-aws-kms-ciphertext"
    assert shared_secret == b"mock-aws-kms-shared-secret"

    decapsulator = backend.decapsulator_for("pqc-kem-1")
    assert decapsulator(ciphertext) == b"mock-aws-kms-shared-secret"
    assert client.decapsulate_calls[0]["CiphertextBlob"] == ciphertext

    # A KEM key must refuse to sign (fail closed, not a silent fallback).
    with pytest.raises(BackendUnavailableError):
        backend.signer_for("pqc-kem-1")


def test_aws_kms_unregistered_or_signing_key_cannot_decapsulate() -> None:
    client = MockAwsKmsClient()
    backend = AwsKmsBackend(kms_client=client)

    with pytest.raises(BackendUnavailableError):
        backend.decapsulator_for("never-generated")
    with pytest.raises(BackendUnavailableError):
        backend.encapsulate_for("never-generated")

    backend.generate("sig-key", "ml-dsa-65")
    with pytest.raises(BackendUnavailableError):
        backend.decapsulator_for("sig-key")


@pytest.mark.parametrize("algorithm", ["slh-dsa", "ml-kem-512", "unknown-alg"])
def test_aws_kms_rejects_unsupported_algorithms(algorithm: str) -> None:
    """Only QuantX-shipped PQC levels are creatable; the rest fail closed."""
    backend = AwsKmsBackend(kms_client=MockAwsKmsClient())
    with pytest.raises(BackendUnavailableError):
        backend.generate("k", algorithm)


def test_aws_kms_backend_forced_unavailable_raises() -> None:
    backend = AwsKmsBackend(force_unavailable=True)
    with pytest.raises(BackendUnavailableError):
        backend.generate("k1", "ecdsa-p256")
    with pytest.raises(BackendUnavailableError):
        backend.generate("k2", "ml-kem-768")
