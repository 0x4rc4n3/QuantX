"""
Layer: 0 conformance (S-015 / D-014)
Depends on: quantx_core interfaces + reference impls.
Implements: Reusable conformance checks every Layer-0 implementation must pass.
Outside: Adapter-specific behavior (see test_signer_verifier_conformance.py).
Inside: The interface contract only: KV get/set/delete/TTL/overwrite, replay
consume-once (incl. TTL reuse), rate-limit window counting, canonicalizer
determinism + key-order independence + type strictness, clock awareness.
Security notes: Conformance is necessary, not sufficient (D-014): an option is
`available` only after this suite AND its recipe end-to-end test pass in CI.
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any, Callable

import pytest
from quantx_core.exceptions.malformed_input_error import MalformedInputError
from quantx_core.interfaces.canonicalizer import Canonicalizer
from quantx_core.interfaces.clock import Clock
from quantx_core.interfaces.key_value_store import KeyValueStore
from quantx_core.interfaces.rate_limiter import RateLimiter
from quantx_core.interfaces.replay_store import ReplayStore
from quantx_core.types.ttl import TTL


class FakeClock:
    """Deterministic Clock for conformance: fixed start, manual advance."""

    def __init__(self, start: datetime | None = None) -> None:
        self._now = start or datetime(2026, 1, 1, tzinfo=timezone.utc)

    def now(self) -> datetime:
        return self._now

    def advance(self, **kwargs: Any) -> None:
        self._now = self._now + timedelta(**kwargs)


def assert_clock_conformance(clock: Clock) -> None:
    now = clock.now()
    assert isinstance(now, datetime)
    assert now.tzinfo is not None and now.utcoffset() is not None  # SR-14: aware UTC


def assert_kv_conformance(
    store: KeyValueStore,
    advance: Callable[..., None] | None = None,
) -> None:
    """KeyValueStore: miss=None, round-trip, overwrite, delete, TTL expiry."""
    assert store.get("conf:missing") is None
    store.set("conf:k", b"v1")
    assert store.get("conf:k") == b"v1"
    store.set("conf:k", b"v2")  # overwrite same key
    assert store.get("conf:k") == b"v2"
    store.delete("conf:k")
    assert store.get("conf:k") is None
    store.delete("conf:k")  # delete is idempotent, never raises
    if advance is not None:  # TTL semantics require a controllable clock
        store.set("conf:ttl", b"alive", ttl=TTL(seconds=60))
        assert store.get("conf:ttl") == b"alive"
        advance(seconds=61)
        assert store.get("conf:ttl") is None


def assert_replay_conformance(
    replay: ReplayStore,
    advance: Callable[..., None] | None = None,
) -> None:
    """ReplayStore: first consume True, replay False; TTL expiry frees token."""
    assert replay.consume_once("conf:tok-1") is True
    assert replay.consume_once("conf:tok-1") is False  # SR-11 replay rejected
    assert replay.consume_once("conf:tok-2") is True  # distinct token unaffected
    if advance is not None:
        assert replay.consume_once("conf:tok-ttl", ttl=TTL(seconds=30)) is True
        advance(seconds=31)
        assert replay.consume_once("conf:tok-ttl", ttl=TTL(seconds=30)) is True


def assert_rate_limiter_conformance(
    limiter: RateLimiter,
    advance: Callable[..., None] | None = None,
    limit: int = 3,
    window_seconds: int = 60,
) -> None:
    """RateLimiter: exactly `limit` allows per identity per window, then deny."""
    for _ in range(limit):
        assert limiter.allow("conf:alice") is True
    assert limiter.allow("conf:alice") is False  # SR-5: over limit denied
    assert limiter.allow("conf:bob") is True  # per-identity independence
    if advance is not None:
        advance(seconds=window_seconds + 1)
        assert limiter.allow("conf:alice") is True  # new window resets


def assert_canonicalizer_conformance(canonicalizer: Canonicalizer) -> None:
    """Canonicalizer (RFC 8785/JCS): deterministic, order-independent, strict."""
    data: dict[str, Any] = {"b": 1, "a": [True, None, "x"], "c": {"z": 2, "y": 1.5}}
    first = canonicalizer.canonicalize(data)
    assert first == canonicalizer.canonicalize(data)  # deterministic
    shuffled: dict[str, Any] = {"c": {"y": 1.5, "z": 2}, "a": [True, None, "x"], "b": 1}
    assert first == canonicalizer.canonicalize(shuffled)  # key order irrelevant
    assert first.startswith(b"{") and b" " not in first  # compact, no whitespace
    with pytest.raises(MalformedInputError):
        canonicalizer.canonicalize({"bad": float("nan")})
    not_a_mapping: Any = [1, 2, 3]
    with pytest.raises(MalformedInputError):
        canonicalizer.canonicalize(not_a_mapping)  # Mapping only
    with pytest.raises(MalformedInputError):
        canonicalizer.canonicalize({"bad": object()})
