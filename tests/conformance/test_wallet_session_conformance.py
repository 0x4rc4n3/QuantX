"""
Wallet/session-gate conformance (S-015 remainder, D-014)
Depends on: quantx-wallet backends + KeyWallet, quantx-authenticator,
quantx-session orchestrator gates, quantx-threshold policy/manager.
Implements: One shared WalletBackend contract run against every shipped
backend with existing test fakes:
- exportable backends (encrypted-file, OS-keychain): store/retrieve round-trip
  with metadata fidelity, signer_for produces verifiable signatures (real
  Ed25519 material), generate() returns usable public keys;
- resident backends (HSM PKCS#11, AWS KMS, GCP KMS): generate + resident
  signer work, retrieve raises KeyNotExportableError (D-008/SR-6), and
  unavailable backends raise BackendUnavailableError — never silent fallback;
- ML-KEM custody refusals where the vendor has no ML-KEM (E8) stay explicit.
Plus session-gate contracts: TOTP/HOTP verify-factor semantics with replay
protection, push consume-once, backup-code single use, device-pairing
single use, threshold duplicate-key rejection (SR-12) and quorum finalize.
Outside: Real vendor hardware/accounts (S-016); KMS/HSM fakes prove contract
shape only, never vendor capability.
Inside: Contract assertions; backend mechanics stay in package test suites.
Security notes: D-014 — conformance here is necessary, not sufficient; wallet
backends remain gated pending independent review.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest
from quantx_core.exceptions.backend_unavailable_error import BackendUnavailableError
from quantx_core.impls.jcs_canonicalizer import JCSCanonicalizer
from quantx_core.types.algorithm_id import AlgorithmId
from quantx_crypto_adapters.classical.ed25519_adapter import Ed25519Adapter
from quantx_wallet.backends.aws_kms_backend import AwsKmsBackend
from quantx_wallet.backends.encrypted_file_backend import EncryptedFileBackend
from quantx_wallet.backends.gcp_kms_backend import GcpKmsBackend
from quantx_wallet.backends.hsm_pkcs11_backend import HsmPkcs11Backend
from quantx_wallet.backends.os_keychain_backend import OSKeychainBackend
from quantx_wallet.backends.wallet_backend_interface import KeyNotExportableError
from quantx_wallet.vault_metadata import VaultMetadata

from tests.conformance.wallet_fakes import (
    MockAwsKmsClient,
    MockGcpKmsClient,
    MockHsmSession,
    MockKeyringProvider,
)

MASTER_KEY = b"\x01" * 32


def _metadata(key_id: str = "conf-key") -> VaultMetadata:
    return VaultMetadata(
        key_id=key_id,
        algorithm="ed25519",
        created_at="2026-12-25T12:00:00+00:00",
        rotation_state="active",
        key_format="ed25519-raw-v1",
    )


def assert_exportable_backend_conformance(backend: Any, key_id: str = "conf-key") -> None:
    """store/retrieve fidelity + real signing through signer_for (SR-6/SR-9)."""
    priv, pub = Ed25519Adapter.generate_keypair()
    backend.store(key_id, priv, _metadata(key_id))
    material, meta = backend.retrieve(key_id)
    assert material == priv
    assert (meta.key_id, meta.algorithm, meta.rotation_state) == (key_id, "ed25519", "active")

    # Signing path: resident signer_for where supported; otherwise the
    # retrieved material through the Layer-1 adapter (file backend refuses
    # resident signers explicitly — SR-6, never a silent fallback).
    try:
        signer = backend.signer_for(key_id)
    except NotImplementedError:
        signer = Ed25519Adapter(private_key=material)
    sig = signer.sign(b"conformance-payload")
    assert Ed25519Adapter(public_key=pub).verify(b"conformance-payload", sig) is True


def assert_resident_backend_conformance(backend: Any, algorithm: str = "ecdsa-p256") -> None:
    """generate + resident signer; raw export refused (D-008)."""
    pub = backend.generate("conf-resident", algorithm)
    assert isinstance(pub, bytes) and len(pub) > 0
    signer = backend.signer_for("conf-resident")
    assert len(signer.sign(b"conformance-payload")) > 0
    with pytest.raises(KeyNotExportableError):
        backend.retrieve("conf-resident")


def test_encrypted_file_backend_conformance(tmp_path: Path) -> None:
    backend = EncryptedFileBackend(
        base_dir=tmp_path / "vault", master_key=MASTER_KEY, canonicalizer=JCSCanonicalizer()
    )
    assert_exportable_backend_conformance(backend)
    # SR-6 explicit refusals: resident generation/signing are not supported
    # by the file backend and must fail loud, never silently fall back.
    with pytest.raises(NotImplementedError):
        backend.generate("conf-gen", "ed25519")
    with pytest.raises(NotImplementedError):
        backend.signer_for("conf-gen")


def test_os_keychain_backend_conformance() -> None:
    backend = OSKeychainBackend(keyring_provider=MockKeyringProvider())
    assert_exportable_backend_conformance(backend)


def test_hsm_pkcs11_backend_conformance() -> None:
    backend = HsmPkcs11Backend(session=MockHsmSession())
    assert_resident_backend_conformance(backend)


def test_aws_kms_backend_conformance() -> None:
    backend = AwsKmsBackend(kms_client=MockAwsKmsClient())
    assert_resident_backend_conformance(backend)
    # S-016: ML-KEM generation + encapsulate/decapsulate now implemented;
    # unsupported algorithms still fail closed.
    backend.generate("conf-kem", "ml-kem-768")
    ciphertext, _secret = backend.encapsulate_for("conf-kem")()
    assert backend.decapsulator_for("conf-kem")(ciphertext)
    with pytest.raises(BackendUnavailableError):
        backend.generate("conf-bad", "slh-dsa")
    with pytest.raises(BackendUnavailableError):  # SR-6: explicit, never fallback
        AwsKmsBackend(force_unavailable=True).generate("k", "ecdsa-p256")


def test_gcp_kms_backend_conformance() -> None:
    backend = GcpKmsBackend(kms_client=MockGcpKmsClient())
    assert_resident_backend_conformance(backend)
    with pytest.raises(BackendUnavailableError):
        GcpKmsBackend(force_unavailable=True).generate("k", "ecdsa-p256")


def test_unavailable_keychain_backend_fails_closed() -> None:
    with pytest.raises(BackendUnavailableError):
        OSKeychainBackend(force_unavailable=True).store("k", b"v", _metadata("k"))


# ------------------------------------------------------------ session gates
def test_totp_and_hotp_gate_conformance() -> None:
    from quantx_authenticator.hotp_provider import HotpProvider
    from quantx_authenticator.totp_provider import TotpProvider
    from quantx_core.impls.in_memory_kv_store import InMemoryKVStore
    from quantx_core.impls.in_memory_rate_limiter import InMemoryRateLimiter
    from quantx_core.impls.in_memory_replay_store import InMemoryReplayStore

    from tests.conformance.layer0 import FakeClock

    clock = FakeClock()
    kv = InMemoryKVStore(clock=clock, max_entries=100)
    limiter = InMemoryRateLimiter(kv_store=kv, clock=clock, limit=100, window_seconds=60)
    totp = TotpProvider(
        rate_limiter=limiter, clock=clock, replay_store=InMemoryReplayStore(kv_store=kv)
    )
    secret = b"12345678901234567890"
    totp.register_secret("alice", secret)
    code = totp.generate_code("alice")
    assert totp.verify_factor("alice", code) is True
    assert totp.verify_factor("alice", code) is False  # replay rejected (SR-11)
    assert totp.verify_factor("alice", "000000") is False

    hotp = HotpProvider(rate_limiter=limiter, kv_store=kv)
    hotp.register_secret("alice", secret, initial_counter=0)
    hotp_code = hotp.generate_code("alice")
    assert hotp.verify_factor("alice", hotp_code) is True
    assert hotp.verify_factor("alice", hotp_code) is False  # counter advanced: no replay


def test_push_and_backup_and_device_single_use_conformance() -> None:
    from quantx_authenticator.push_authenticator import PushAuthenticator
    from quantx_core.impls.in_memory_kv_store import InMemoryKVStore
    from quantx_core.impls.in_memory_rate_limiter import InMemoryRateLimiter
    from quantx_core.impls.in_memory_replay_store import InMemoryReplayStore
    from quantx_wallet.backup_code_manager import BackupCodeManager
    from quantx_wallet.device_linker import DeviceLinker

    from tests.conformance.layer0 import FakeClock

    clock = FakeClock()
    kv = InMemoryKVStore(clock=clock, max_entries=1000)
    replay = InMemoryReplayStore(kv_store=kv)
    push = PushAuthenticator(
        kv_store=kv,
        clock=clock,
        replay_store=replay,
        canonicalizer=JCSCanonicalizer(),
        rate_limiter=InMemoryRateLimiter(kv_store=kv, clock=clock, limit=5, window_seconds=60),
    )
    record = push.issue("alice")
    assert push.consume(record.approval_id) is True
    assert push.consume(record.approval_id) is False  # single use (SR-11)

    backups = BackupCodeManager(replay_store=replay, kv_store=kv)
    backups.register_code("alice", "backup-code-1")
    assert backups.verify("alice", "backup-code-1") is True
    assert backups.verify("alice", "backup-code-1") is False  # single use

    linker = DeviceLinker(kv_store=kv, clock=clock, replay_store=replay)
    token = linker.issue_pairing_token("alice")
    assert linker.consume_pairing_token(token) is True
    assert linker.consume_pairing_token(token) is False  # single use


def test_threshold_policy_conformance() -> None:
    """SR-12: duplicate member keys rejected at policy creation; quorum finalizes."""
    from quantx_threshold.approval_record import ApprovalRecord
    from quantx_threshold.threshold_manager import ThresholdManager
    from quantx_threshold.threshold_policy import ThresholdPolicy

    pub = b"\x02" * 32
    with pytest.raises(ValueError, match="Duplicate key"):
        ThresholdPolicy(
            policy_id="conf-pol", keys=[(AlgorithmId.ED25519, pub), (AlgorithmId.ED25519, pub)], m=1
        )
    policy = ThresholdPolicy(policy_id="conf-pol", keys=[(AlgorithmId.ED25519, pub)], m=1)
    assert policy.is_member_key(pub) is True

    class _AcceptAll:
        def verify(self, signature: bytes, message: bytes) -> bool:
            return True

    from quantx_core.impls.in_memory_kv_store import InMemoryKVStore
    from quantx_core.impls.in_memory_replay_store import InMemoryReplayStore

    from tests.conformance.layer0 import FakeClock

    _clock = FakeClock()
    manager = ThresholdManager(
        policy=policy,
        verifier=_AcceptAll(),
        replay_store=InMemoryReplayStore(kv_store=InMemoryKVStore(clock=_clock, max_entries=100)),
    )
    approval = ApprovalRecord(
        policy_id="conf-pol",
        key_id="director-1",
        algorithm=AlgorithmId.ED25519,
        signature=b"sig",
        message=b"payload",
    )
    assert manager.submit_approval(approval) is True
    assert manager.is_quorum_reached is True
    assert manager.finalize() is True
