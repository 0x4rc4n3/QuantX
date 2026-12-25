"""Shared mock verifier for quantx-threshold tests.

Layer: 8
Depends on: None
Implements: MockVerifier
Outside: Production verifiers (see quantx_core.interfaces.verifier)
Inside: In-memory fake returning True only for b"valid-signature"
Security notes: Test double only; never import from production code.
"""

from __future__ import annotations


class MockVerifier:
    """Mock verifier returning True for valid signatures."""

    def verify(self, signature: bytes, message: bytes) -> bool:
        return signature == b"valid-signature"
