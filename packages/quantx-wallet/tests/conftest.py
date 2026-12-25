"""Shared test fixtures for quantx-wallet test suite.

Layer: 6-7
Depends on: quantx_core, quantx_wallet
Implements: Pytest fixtures for backends, key wallets, recovery managers, and corrupted vaults
Outside: Test assertion logic
Inside: Fixture provisioning for unit and security suites
Security notes: Provides fixtures for SR-06, SR-09, SR-11 verification.
"""

from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path

import pytest
from quantx_core.impls.in_memory_kv_store import InMemoryKVStore
from quantx_core.impls.in_memory_replay_store import InMemoryReplayStore
from quantx_core.impls.jcs_canonicalizer import JCSCanonicalizer
from quantx_core.interfaces.clock import Clock
from quantx_wallet.backends.encrypted_file_backend import EncryptedFileBackend


class FakeClock(Clock):
    """Controllable clock for wallet test fixtures."""

    def __init__(self, start_time: datetime | None = None) -> None:
        self._current_time = start_time or datetime(2026, 10, 10, 12, 0, 0, tzinfo=timezone.utc)

    def now(self) -> datetime:
        return self._current_time

    def set_time(self, new_time: datetime) -> None:
        self._current_time = new_time


@pytest.fixture
def fake_clock() -> FakeClock:
    return FakeClock()


@pytest.fixture
def master_key() -> bytes:
    return b"\x01" * 32


@pytest.fixture
def canonicalizer() -> JCSCanonicalizer:
    return JCSCanonicalizer()


@pytest.fixture
def kv_store(fake_clock: FakeClock) -> InMemoryKVStore:
    return InMemoryKVStore(clock=fake_clock)


@pytest.fixture
def replay_store(kv_store: InMemoryKVStore) -> InMemoryReplayStore:
    return InMemoryReplayStore(kv_store=kv_store)


@pytest.fixture
def encrypted_file_backend(
    tmp_path: Path,
    master_key: bytes,
    canonicalizer: JCSCanonicalizer,
) -> EncryptedFileBackend:
    return EncryptedFileBackend(
        base_dir=tmp_path / "vault",
        master_key=master_key,
        canonicalizer=canonicalizer,
    )
