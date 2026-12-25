"""Hybrid TLS capability probe for the running Python/OpenSSL stack (S-017).

Layer: sidecar
Depends on: stdlib ``ssl`` only.
Implements: ``probe_tls_capability`` — reports whether this stack can
(a) restrict negotiated key-exchange groups to the required hybrid group
and (b) read back the negotiated group from a live connection, which is
what D-016 requires before ``tls_enforcement: required`` may start.
Outside: Terminating TLS, building server contexts for uvicorn, and any
fallback that weakens enforcement. A stack that cannot prove both
capabilities is reported incapable, and startup must refuse (fail closed).
Inside: Feature detection against the stdlib ``ssl`` surface actually
present at runtime. No version-string guessing: OpenSSL 3.5+ added
``SSLContext.groups`` / ``get_groups``-style APIs in some bindings, but
CPython's ``ssl`` module exposes no group restriction or readback as of
3.12, so detection is attribute-based and conservative.
Security notes: This probe never enables a weaker mode. ``capable=False``
with ``tls_enforcement: required`` is a startup refusal, matching the
D-016 terminator requirement (ship a controlled terminator in-image and
pass the negotiated group over a local socket).
"""

from __future__ import annotations

import ssl
from dataclasses import dataclass


@dataclass(frozen=True)
class TlsCapability:
    """Result of probing group restriction + negotiated-group readback."""

    openssl_version: str
    can_restrict_groups: bool
    can_readback_group: bool
    required_group: str = "X25519MLKEM768"

    @property
    def capable(self) -> bool:
        """True only when both restriction and readback are available."""
        return self.can_restrict_groups and self.can_readback_group

    def refusal_reason(self) -> str:
        """Human-readable reason startup must refuse (empty when capable)."""
        if self.capable:
            return ""
        missing = []
        if not self.can_restrict_groups:
            missing.append("cannot restrict negotiated groups to the required hybrid group")
        if not self.can_readback_group:
            missing.append("cannot read back the negotiated group from the live connection")
        return (
            f"tls_enforcement: required is unsupported on this stack "
            f"({ssl.OPENSSL_VERSION}): " + "; ".join(missing) + ". "
            "Per D-016/S-017, ship the in-image TLS terminator that passes "
            "the negotiated group over a local socket, or run a stack with "
            "group restriction + readback. Refusing to start (fail closed)."
        )


def probe_tls_capability() -> TlsCapability:
    """Detect group restriction/readback support in stdlib ``ssl``.

    Restriction is credited only if the context object exposes a groups
    attribute/setter or a ``set_groups``-style method; readback only if it
    exposes a group getter. Attribute presence on the *class* is checked
    (not just instances) so detection works before any context exists.
    """
    ctx_type = ssl.SSLContext
    group_attrs = {name.lower() for name in dir(ctx_type) if "group" in name.lower()}
    can_restrict = any(
        marker in group_attrs for marker in ("groups", "set_groups", "set_group", "_groups")
    )
    can_readback = any(
        marker in group_attrs
        for marker in ("get_group", "negotiated_group", "selected_group", "_group")
    )
    # A bare ``groups`` attribute alone does not prove readback of the
    # *negotiated* group; require an explicit getter-style name for it.
    if can_restrict and not any(
        marker in group_attrs for marker in ("get_group", "negotiated_group", "selected_group")
    ):
        can_readback = False
    return TlsCapability(
        openssl_version=ssl.OPENSSL_VERSION,
        can_restrict_groups=can_restrict,
        can_readback_group=can_readback,
    )
