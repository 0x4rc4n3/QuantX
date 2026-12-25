"""Shared mock backends for quantx-wallet tests.

Layer: 6-7
Depends on: None (stdlib typing only)
Implements: MockKeyringProvider, MockHsmSession, MockAwsKmsClient, MockGcpKmsClient
Outside: Production custody backends (see quantx_wallet.backends)
Inside: In-memory fakes exercised by backend unit tests
Security notes: Test doubles only; never import from production code.
"""

from __future__ import annotations

from typing import Any


class MockKeyringProvider:
    """Mock OS Keychain service provider."""

    def __init__(self) -> None:
        self.passwords: dict[tuple[str, str], str] = {}

    def set_password(self, service: str, username: str, password: str) -> None:
        self.passwords[(service, username)] = password

    def get_password(self, service: str, username: str) -> str | None:
        return self.passwords.get((service, username))


class MockHsmSession:
    """Mock PKCS#11 session simulating token-resident keys."""

    def __init__(self, key_id: str = "test-key-1") -> None:
        self.keys: dict[str, bytes] = {key_id: b"mock-public-key-bytes"}
        self.signatures: dict[str, bytes] = {}

    def get_algorithm(self, key_id: str) -> str:
        return "ed25519"

    def generate_keypair(self, key_id: str, algorithm: str) -> bytes:
        pub = f"pub-{key_id}-{algorithm}".encode("utf-8")
        self.keys[key_id] = pub
        return pub

    def sign(self, key_id: str, message: bytes) -> bytes:
        sig = f"sig-for-{key_id}:{len(message)}".encode("utf-8")
        self.signatures[key_id] = sig
        return sig

    def decapsulate(self, key_id: str, ciphertext: bytes) -> bytes:
        return f"shared-secret-for-{key_id}".encode("utf-8")


class MockAwsKmsClient:
    """Mock AWS KMS client recording calls for assertion in tests."""

    def __init__(self) -> None:
        self.keys: dict[str, dict[str, Any]] = {}
        self.create_key_calls: list[dict[str, Any]] = []
        self.sign_calls: list[dict[str, Any]] = []
        self.encapsulate_calls: list[dict[str, Any]] = []
        self.decapsulate_calls: list[dict[str, Any]] = []

    def create_key(self, **kwargs: Any) -> dict[str, Any]:
        self.create_key_calls.append(kwargs)
        arn = f"arn:aws:kms:us-east-1:123456789012:key/mock-{len(self.keys) + 1}"
        self.keys[arn] = dict(kwargs)
        return {"KeyMetadata": {"Arn": arn}}

    def get_public_key(self, KeyId: str) -> dict[str, Any]:
        return {"PublicKey": b"mock-aws-kms-public-key"}

    def sign(
        self,
        KeyId: str,
        Message: bytes,
        MessageType: str,
        SigningAlgorithm: str,
    ) -> dict[str, Any]:
        self.sign_calls.append(
            {
                "KeyId": KeyId,
                "Message": Message,
                "MessageType": MessageType,
                "SigningAlgorithm": SigningAlgorithm,
            }
        )
        return {"Signature": b"mock-aws-kms-signature"}

    def encapsulate(self, KeyId: str) -> dict[str, Any]:
        self.encapsulate_calls.append({"KeyId": KeyId})
        return {
            "CiphertextBlob": b"mock-aws-kms-ciphertext",
            "Plaintext": b"mock-aws-kms-shared-secret",
        }

    def decapsulate(self, KeyId: str, CiphertextBlob: bytes) -> dict[str, Any]:
        self.decapsulate_calls.append({"KeyId": KeyId, "CiphertextBlob": CiphertextBlob})
        return {"Plaintext": b"mock-aws-kms-shared-secret"}


class MockGcpKmsClient:
    """Mock GCP KMS client."""

    def __init__(self) -> None:
        self.keys: dict[str, Any] = {}

    def create_crypto_key(self, parent: str, crypto_key_id: str, crypto_key: dict[str, Any]) -> Any:
        class CryptoKey:
            name = f"{parent}/cryptoKeys/{crypto_key_id}"

        return CryptoKey()

    def get_public_key(self, name: str) -> Any:
        class PublicKey:
            pem = "-----BEGIN PUBLIC KEY-----\nMOCK\n-----END PUBLIC KEY-----"

        return PublicKey()

    def asymmetric_sign(self, name: str, data: bytes) -> Any:
        class SignResponse:
            signature = b"mock-gcp-kms-signature"

        return SignResponse()

    def asymmetric_decrypt(self, name: str, ciphertext: bytes) -> Any:
        class DecryptResponse:
            plaintext = b"mock-gcp-kms-plaintext"

        return DecryptResponse()
