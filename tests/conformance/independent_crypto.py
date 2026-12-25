"""
Independent second implementation for S-002 interoperability (Step 7).
Depends on: stdlib only (hashlib, hmac). Deliberately NOT cryptography.
Implements: RFC 8032 Ed25519 verification from scratch (field/curve math in
plain Python big-int arithmetic) and HKDF-SHA256 (RFC 5869) built on hmac.
Outside: Signing, key generation, ML-DSA/ML-KEM (no pure-Python second
implementation is attempted for FIPS 204/203 — see interop test docstring).
Inside: Verify-only Ed25519 ([S]B == R + [H(R,A,M)]A, cofactorless as in
RFC 8032 §5.1.7 with strict point decoding) and HKDF extract+expand.
Security notes: TEST-ONLY reference code for cross-checking frozen vectors.
Pure-Python big-int arithmetic is NOT constant-time and must never be used
with real keys in production.
"""

from __future__ import annotations

import hashlib
import hmac
import struct

# --- Ed25519 field/curve constants (RFC 8032 §5.1) ---
_Q = 2**255 - 19
_L = 2**252 + 27742317777372353535851937790883648493
_D = (-121665 * pow(121666, _Q - 2, _Q)) % _Q
_I = pow(2, (_Q - 1) // 4, _Q)  # sqrt(-1)


def _decode_int(data: bytes) -> int:
    return int.from_bytes(data, "little")


def _decode_point(data: bytes) -> tuple[int, int]:
    """Strictly decode a compressed Ed25519 point; raise ValueError if invalid."""
    if len(data) != 32:
        raise ValueError("point must be 32 bytes")
    bits = _decode_int(data)
    y = bits & ((1 << 255) - 1)
    sign_x = (bits >> 255) & 1
    if y >= _Q:
        raise ValueError("y coordinate out of range")
    # x^2 = (y^2 - 1) / (d y^2 + 1)  (mod q)
    u = (y * y - 1) % _Q
    v = (_D * y * y + 1) % _Q
    # RFC 8032 §5.1.3 recovery via exponentiation (exact):
    xx = u * pow(v, _Q - 2, _Q) % _Q
    x = pow(xx, (_Q + 3) // 8, _Q)
    if (x * x - xx) % _Q != 0:
        x = x * _I % _Q
    if (x * x - xx) % _Q != 0:
        raise ValueError("point not on curve")
    if x % 2 != sign_x:
        x = _Q - x
    if x == 0 and sign_x == 1:
        raise ValueError("invalid sign bit for zero x")
    return x, y


def _add(p1: tuple[int, int], p2: tuple[int, int]) -> tuple[int, int]:
    x1, y1 = p1
    x2, y2 = p2
    t = _D * x1 * x2 * y1 * y2 % _Q
    x3 = (x1 * y2 + x2 * y1) * pow(1 + t, _Q - 2, _Q) % _Q
    y3 = (y1 * y2 + x1 * x2) * pow(1 - t, _Q - 2, _Q) % _Q
    return x3, y3


def _scalarmult(point: tuple[int, int], scalar: int) -> tuple[int, int]:
    result = (0, 1)  # neutral element
    addend = point
    while scalar:
        if scalar & 1:
            result = _add(result, addend)
        addend = _add(addend, addend)
        scalar >>= 1
    return result


def _encode_point(point: tuple[int, int]) -> bytes:
    x, y = point
    bits = y | ((x & 1) << 255)
    return bits.to_bytes(32, "little")


# Base point B (RFC 8032 §5.1): y = 4/5 mod q, even x.
_BY = 4 * pow(5, _Q - 2, _Q) % _Q


def _base_point() -> tuple[int, int]:
    # Recover Bx from By with even sign (RFC 8032 decoding with sign bit 0).
    bits = _BY
    return _decode_point(bits.to_bytes(32, "little"))


_BASE = _base_point()


def ed25519_verify(public_key: bytes, message: bytes, signature: bytes) -> bool:
    """RFC 8032 §5.1.7 verification: [S]B == R + [H(R,A,M)]A. Never raises."""
    try:
        if len(public_key) != 32 or len(signature) != 64:
            return False
        a_point = _decode_point(public_key)
        r_bytes = signature[:32]
        r_point = _decode_point(r_bytes)
        s = _decode_int(signature[32:])
        if s >= _L:
            return False
        h = _decode_int(hashlib.sha512(r_bytes + public_key + message).digest()) % _L
        left = _scalarmult(_BASE, s)
        right = _add(r_point, _scalarmult(a_point, h))
        return _encode_point(left) == _encode_point(right)
    except Exception:
        return False


# --- HKDF-SHA256 (RFC 5869) on stdlib hmac ---
def hkdf_sha256(ikm: bytes, info: bytes, length: int = 32, salt: bytes | None = None) -> bytes:
    if salt is None:
        salt = b"\x00" * 32
    prk = hmac.new(salt, ikm, hashlib.sha256).digest()
    out = b""
    block = b""
    counter = 1
    while len(out) < length:
        block = hmac.new(prk, block + info + bytes([counter]), hashlib.sha256).digest()
        out += block
        counter += 1
    return out[:length]


def quantx_hkdf_info(components: list[tuple[str, bytes, bytes]]) -> bytes:
    """V2 §7 info encoding, reimplemented independently (struct only)."""
    info = bytearray(b"QuantX-KEM-v1\x00")
    info.append(len(components))
    for alg, pub, ct in components:
        a = alg.encode()
        info += struct.pack(">H", len(a)) + a
        info += struct.pack(">I", len(pub)) + pub
        info += struct.pack(">I", len(ct)) + ct
    return bytes(info)
