"""S-017: hybrid TLS capability probe + middleware fail-closed tests.

Layer: sidecar
Depends on: quantx_service.tls_capability, quantx_service.middleware.
hybrid_tls_enforcement, quantx_service.cli.main.
Implements: (1) The capability probe's verdict on the running stack is
honest — stdlib ssl here (OpenSSL 3.0.13) has no group restriction or
readback API, so the probe must report incapable and startup with
tls_enforcement=required must refuse. (2) The middleware rejects missing,
empty, classical-only, and malformed groups under enforcement=required,
accepts only the required hybrid group spellings, and passes through
untouched when enforcement is off or the scope is not HTTP.
Outside: A real TLS handshake proving group negotiation (no stack in this
repo can do it — see docs/TLS_ENFORCEMENT.md); the D-016 terminator.
Security notes: Every rejection path must fail closed; a capability
regression (probe claiming support that is absent) must fail here.
Async middleware is driven with asyncio.run — the repo has no
pytest-asyncio dependency and none is added for this.
"""

from __future__ import annotations

import asyncio
import ssl
from collections.abc import MutableMapping
from typing import Any

import pytest
from quantx_service.middleware.hybrid_tls_enforcement import (
    HybridTLSEnforcementMiddleware,
)
from quantx_service.tls_capability import TlsCapability, probe_tls_capability

# ---------------------------------------------------------------------------
# Capability probe
# ---------------------------------------------------------------------------


def test_probe_reports_openssl_version() -> None:
    cap = probe_tls_capability()
    assert cap.openssl_version == ssl.OPENSSL_VERSION
    assert cap.required_group == "X25519MLKEM768"


def test_probe_verdict_matches_stdlib_surface() -> None:
    """Probe claims must match attributes actually present on SSLContext."""
    cap = probe_tls_capability()
    group_attrs = {name.lower() for name in dir(ssl.SSLContext) if "group" in name.lower()}
    if cap.can_restrict_groups:
        assert group_attrs, "probe claims restriction but ssl exposes no group API"
    if cap.can_readback_group:
        assert any(
            m in group_attrs for m in ("get_group", "negotiated_group", "selected_group")
        ), "probe claims readback but no getter-style group API exists"


def test_probe_capable_requires_both() -> None:
    assert TlsCapability("x", True, True).capable
    assert not TlsCapability("x", True, False).capable
    assert not TlsCapability("x", False, True).capable
    assert not TlsCapability("x", False, False).capable


def test_refusal_reason_names_missing_capabilities() -> None:
    cap = TlsCapability(ssl.OPENSSL_VERSION, False, False)
    reason = cap.refusal_reason()
    assert "Refusing to start (fail closed)" in reason
    assert "restrict" in reason
    assert "read back" in reason
    assert "D-016" in reason
    assert TlsCapability("x", True, True).refusal_reason() == ""


def test_current_stack_probe_is_honest() -> None:
    """On stdlib ssl without group APIs the probe must say incapable.

    If a future Python/OpenSSL gains real group APIs this test flips with
    the probe — that is intentional: update docs/TLS_ENFORCEMENT.md then.
    """
    cap = probe_tls_capability()
    group_attrs = {name.lower() for name in dir(ssl.SSLContext) if "group" in name.lower()}
    if not group_attrs:
        assert not cap.capable
        assert cap.refusal_reason() != ""


# ---------------------------------------------------------------------------
# Middleware behavior (ASGI-level, no handshake)
# ---------------------------------------------------------------------------


class _RecordingApp:
    def __init__(self) -> None:
        self.calls: list[dict[str, Any]] = []

    async def __call__(self, scope: Any, receive: Any, send: Any) -> None:
        self.calls.append(dict(scope))


async def _drive(
    mw: HybridTLSEnforcementMiddleware,
    scope: dict[str, Any],
    sent: list[dict[str, Any]],
) -> None:
    async def send(message: MutableMapping[str, Any]) -> None:
        sent.append(dict(message))

    async def receive() -> dict[str, Any]:
        return {"type": "http.request"}

    await mw(scope, receive, send)


def _run_middleware(
    mw: HybridTLSEnforcementMiddleware, scope: dict[str, Any]
) -> list[dict[str, Any]]:
    sent: list[dict[str, Any]] = []
    asyncio.run(_drive(mw, scope, sent))
    return sent


def test_required_rejects_missing_group() -> None:
    app = _RecordingApp()
    mw = HybridTLSEnforcementMiddleware(app, tls_enforcement="required")
    sent = _run_middleware(mw, {"type": "http"})
    assert app.calls == []
    assert sent and sent[0]["status"] == 400


def test_required_rejects_classical_only_group() -> None:
    app = _RecordingApp()
    mw = HybridTLSEnforcementMiddleware(app, tls_enforcement="required")
    sent = _run_middleware(mw, {"type": "http", "tls_group": "x25519"})
    assert app.calls == []
    assert sent and sent[0]["status"] == 400


@pytest.mark.parametrize(
    "group",
    ["x25519mlkem768", "X25519MLKEM768", "x25519_mlkem768", "x25519-mlkem768"],
)
def test_required_accepts_hybrid_group_spellings(group: str) -> None:
    app = _RecordingApp()
    mw = HybridTLSEnforcementMiddleware(app, tls_enforcement="required")
    _run_middleware(mw, {"type": "http", "tls_group": group})
    assert len(app.calls) == 1


def test_required_reads_nested_tls_group() -> None:
    app = _RecordingApp()
    mw = HybridTLSEnforcementMiddleware(app, tls_enforcement="required")
    _run_middleware(mw, {"type": "http", "tls": {"group": "x25519mlkem768"}})
    assert len(app.calls) == 1


def test_required_rejects_non_dict_tls_info() -> None:
    app = _RecordingApp()
    mw = HybridTLSEnforcementMiddleware(app, tls_enforcement="required")
    sent = _run_middleware(mw, {"type": "http", "tls": "x25519mlkem768"})
    assert app.calls == []
    assert sent and sent[0]["status"] == 400


def test_off_passes_through_without_group() -> None:
    app = _RecordingApp()
    mw = HybridTLSEnforcementMiddleware(app, tls_enforcement="off")
    _run_middleware(mw, {"type": "http"})
    assert len(app.calls) == 1


def test_non_http_scope_passes_through() -> None:
    app = _RecordingApp()
    mw = HybridTLSEnforcementMiddleware(app, tls_enforcement="required")
    _run_middleware(mw, {"type": "websocket"})
    assert len(app.calls) == 1


def test_enforcement_value_is_case_insensitive() -> None:
    app = _RecordingApp()
    mw = HybridTLSEnforcementMiddleware(app, tls_enforcement="REQUIRED")
    sent = _run_middleware(mw, {"type": "http"})
    assert app.calls == []
    assert sent and sent[0]["status"] == 400


# ---------------------------------------------------------------------------
# cmd_run startup gate (via main(["run", ...]) like test_cli.py)
# ---------------------------------------------------------------------------


def test_cmd_run_refuses_required_on_incapable_stack(
    tmp_path: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    """tls_enforcement=required + incapable stack => exit 3, no server."""
    from quantx_service import cli

    config_text = (
        "schema_version: 1\n"
        "environment: dev\n"
        "mode: HYBRID\n"
        "algorithms:\n"
        "  signature: {classical: ed25519, pqc: ml-dsa-65}\n"
        "  kem: {classical: x25519, pqc: ml-kem-768}\n"
        "registry: {config_signing: unsigned}\n"
        "state: {backend: memory}\n"
        "custody: {backend: memory_raw}\n"
        "second_factor: [totp]\n"
        "threshold: {enabled: false}\n"
        "membership_proof: {backend: none}\n"
        "compliance: {scanners: []}\n"
        "service: {auth: bearer, tls_enforcement: required}\n"
    )
    config_path = tmp_path / "quantx.yaml"
    config_path.write_text(config_text, encoding="utf-8")

    if probe_tls_capability().capable:
        pytest.skip("stack gained group APIs; refusal path no longer applies")

    monkeypatch.setattr(cli, "_probe_backends", lambda cfg: True)
    assert cli.main(["run", "--file", str(config_path)]) == 3
