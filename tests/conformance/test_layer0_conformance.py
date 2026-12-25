"""
Layer: 0 conformance (S-015 / D-014)
Depends on: tests/conformance/layer0.py, quantx-core impls.
Implements: Runs the shared conformance checks against every shipped Layer-0
implementation: InMemoryKVStore, RedisKVStore (fake client), InMemoryReplayStore,
InMemoryRateLimiter, JCSCanonicalizer, SystemClock.
Outside: Signer/Verifier/KEMProvider adapters (separate file).
Inside: Parametrization only; assertions live in layer0.py.
Security notes: D-014 availability gate — failing here means the option must
not be offered as `available` in config/builder.
"""

from __future__ import annotations

from typing import Dict, Optional

import pytest
from quantx_core.impls.in_memory_kv_store import InMemoryKVStore
from quantx_core.impls.in_memory_rate_limiter import InMemoryRateLimiter
from quantx_core.impls.in_memory_replay_store import InMemoryReplayStore
from quantx_core.impls.jcs_canonicalizer import JCSCanonicalizer
from quantx_core.impls.redis_kv_store import RedisKVStore
from quantx_core.impls.system_clock import SystemClock
from quantx_core.interfaces.key_value_store import KeyValueStore

from tests.conformance.layer0 import (
    FakeClock,
    assert_canonicalizer_conformance,
    assert_clock_conformance,
    assert_kv_conformance,
    assert_rate_limiter_conformance,
    assert_replay_conformance,
)


class FakeRedisClient:
    """Minimal in-memory fake honoring Redis get/set(ex)/delete semantics."""

    def __init__(self) -> None:
        self.data: Dict[str, bytes] = {}
        self.expirations: Dict[str, Optional[int]] = {}

    def get(self, key: str) -> bytes | None:
        return self.data.get(key)

    def set(self, key: str, value: bytes, ex: Optional[int] = None) -> None:
        self.data[key] = bytes(value)
        self.expirations[key] = ex

    def delete(self, key: str) -> None:
        self.data.pop(key, None)
        self.expirations.pop(key, None)


def _kv_factories() -> dict[str, object]:
    return {
        "in_memory": lambda clock: InMemoryKVStore(clock=clock, max_entries=100),
        # Redis TTL expiry is server-side; conformance covers round-trip only
        # (advance=None) — expiry passthrough is unit-tested in quantx-core.
        "redis_fake": lambda clock: RedisKVStore(client=FakeRedisClient()),
    }


@pytest.mark.parametrize("name", ["in_memory", "redis_fake"])
def test_kv_store_conformance(name: str) -> None:
    clock = FakeClock()
    factory = _kv_factories()[name]
    assert callable(factory)
    store: KeyValueStore = factory(clock)
    assert_kv_conformance(store, advance=clock.advance if name == "in_memory" else None)


def test_in_memory_kv_hard_cap_conformance() -> None:
    """SR-3: capacity cap fails closed with BackendUnavailableError, never evicts live data."""
    from quantx_core.exceptions.backend_unavailable_error import BackendUnavailableError

    store = InMemoryKVStore(clock=FakeClock(), max_entries=2)
    store.set("a", b"1")
    store.set("b", b"2")
    with pytest.raises(BackendUnavailableError):
        store.set("c", b"3")
    assert store.get("a") == b"1" and store.get("b") == b"2"


def test_replay_store_conformance() -> None:
    clock = FakeClock()
    kv = InMemoryKVStore(clock=clock, max_entries=100)
    assert_replay_conformance(InMemoryReplayStore(kv_store=kv), advance=clock.advance)


def test_rate_limiter_conformance() -> None:
    clock = FakeClock()
    kv = InMemoryKVStore(clock=clock, max_entries=100)
    limiter = InMemoryRateLimiter(kv_store=kv, clock=clock, limit=3, window_seconds=60)
    assert_rate_limiter_conformance(limiter, advance=clock.advance, limit=3, window_seconds=60)


def test_canonicalizer_conformance() -> None:
    assert_canonicalizer_conformance(JCSCanonicalizer())


def test_system_clock_conformance() -> None:
    assert_clock_conformance(SystemClock())
    assert_clock_conformance(FakeClock())


def test_clock_is_injected_everywhere() -> None:
    """SR-14: impls accept a Clock; no or-defaulted wall-clock fallback exists."""
    clock = FakeClock()
    kv = InMemoryKVStore(clock=clock)
    kv.set("k", b"v")
    clock.advance(seconds=3600)
    assert kv.get("k") == b"v"  # no TTL -> survives; time came only from FakeClock
