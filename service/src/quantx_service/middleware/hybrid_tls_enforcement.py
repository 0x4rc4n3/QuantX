"""Hybrid TLS 1.3 group enforcement ASGI middleware.

Layer: sidecar
Depends on: quantx_service.config.ServiceConfig, quantx_service.errors.error_envelope.create_error_response
Implements: ASGI middleware inspecting and enforcing required hybrid TLS key exchange groups
Outside: Application-layer signature mode enforcement (handled by SignatureCombiner / SR-1)
Inside: Inspecting ASGI connection TLS parameters and rejecting non-hybrid or missing TLS groups when enforcement is required
Security notes: Transport-layer analogue of SR-1 preventing silent downgrade attacks at the network boundary per D-016. The negotiated group may also arrive via the in-image terminator (service/terminator, S-017): the X-QuantX-TLS-Group header is trusted ONLY when the direct peer is loopback and terminator mode is explicitly enabled — a remote client can never spoof it.
"""

from __future__ import annotations

import ipaddress
from typing import Any, Awaitable, Callable, MutableMapping

from quantx_service.errors.error_envelope import create_error_response

REQUIRED_HYBRID_GROUPS = {"x25519mlkem768", "x25519_mlkem768", "x25519-mlkem768"}

TERMINATOR_GROUP_HEADER = b"x-quantx-tls-group"


def _is_loopback_client(scope: MutableMapping[str, Any]) -> bool:
    """True when the direct ASGI peer is a loopback address."""
    client = scope.get("client")
    if not client or not isinstance(client, (tuple, list)) or not client:
        return False
    try:
        return ipaddress.ip_address(str(client[0])).is_loopback
    except ValueError:
        return False


def _header_group(scope: MutableMapping[str, Any]) -> str | None:
    """Read the terminator's negotiated-group header from ASGI headers."""
    for name, value in scope.get("headers", []) or []:
        if name.lower() == TERMINATOR_GROUP_HEADER:
            decoded: str = value.decode("latin-1")
            return decoded
    return None


class HybridTLSEnforcementMiddleware:
    """Middleware enforcing hybrid TLS 1.3 key-exchange groups."""

    def __init__(
        self,
        app: Any,
        tls_enforcement: str = "off",
        terminator_mode: bool = False,
    ) -> None:
        self.app = app
        self.enforcement = tls_enforcement.lower()
        # Terminator mode (S-017): trust X-QuantX-TLS-Group only from a
        # loopback peer. Enabled explicitly by wiring when the in-image
        # terminator fronts this app; default off (fail closed).
        self.terminator_mode = terminator_mode

    def _negotiated_group(self, scope: MutableMapping[str, Any]) -> Any:
        tls_info = scope.get("tls", {})
        group = scope.get("tls_group") or (
            tls_info.get("group") if isinstance(tls_info, dict) else None
        )
        if group:
            return group
        if self.terminator_mode and _is_loopback_client(scope):
            return _header_group(scope)
        return None

    async def __call__(
        self,
        scope: MutableMapping[str, Any],
        receive: Callable[..., Awaitable[Any]],
        send: Callable[[MutableMapping[str, Any]], Awaitable[None]],
    ) -> None:
        if scope["type"] != "http" or self.enforcement != "required":
            await self.app(scope, receive, send)
            return

        tls_group = self._negotiated_group(scope)

        if not tls_group or str(tls_group).lower() not in REQUIRED_HYBRID_GROUPS:
            response = create_error_response(
                status_code=400,
                code="malformed_request",
                message="Transport connection does not satisfy required hybrid TLS 1.3 group (X25519MLKEM768)",
            )
            await response(scope, receive, send)
            return

        await self.app(scope, receive, send)
