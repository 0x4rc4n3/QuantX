"""S-017/D-016 terminator tests: loopback header trust + live handshake.

Layer: sidecar (S-017)
Depends on: quantx_service.middleware.hybrid_tls_enforcement,
service/terminator/main.go (Go), openssl (test certificate only).
Implements: (1) Middleware matrix for terminator mode — header trusted
only from loopback peers and only when terminator mode is enabled;
remote spoofing and missing groups fail closed. (2) Live handshake
proof — builds the Go terminator, fronts a stub app, and asserts a
hybrid-only client passes with X25519MLKEM768 read back while a
classical-only client fails the handshake. Skipped when Go/openssl are
unavailable (the frozen terminator source is still pinned by text).
Outside: Production certificate management; the Python TLS stack's own
incapability (Step 10 probe remains the fallback gate).
Security notes: Test certificates are generated in tmp_path and never
leave the test run.
"""

from __future__ import annotations

import asyncio
import shutil
import subprocess
from pathlib import Path
from typing import Any

import pytest
from quantx_service.middleware.hybrid_tls_enforcement import (
    HybridTLSEnforcementMiddleware,
)

REPO_ROOT = Path(__file__).resolve().parents[2]
TERMINATOR_DIR = REPO_ROOT / "service" / "terminator"


class _RecordingApp:
    def __init__(self) -> None:
        self.calls: list[dict[str, Any]] = []

    async def __call__(self, scope: Any, receive: Any, send: Any) -> None:
        self.calls.append(dict(scope))


def _run(middleware: HybridTLSEnforcementMiddleware, scope: dict[str, Any]) -> _RecordingApp:
    async def _receive() -> dict[str, Any]:
        return {"type": "http.request", "body": b""}

    sent: list[Any] = []

    async def _send(message: Any) -> None:
        sent.append(message)

    asyncio.run(middleware(scope, _receive, _send))
    app: _RecordingApp = middleware.app
    return app


def _scope(client: Any, group_header: str | None) -> dict[str, Any]:
    headers = []
    if group_header is not None:
        headers.append((b"x-quantx-tls-group", group_header.encode()))
    return {"type": "http", "client": client, "headers": headers, "method": "GET"}


def test_terminator_source_restricts_to_hybrid_group() -> None:
    """Terminator pins CurvePreferences to X25519MLKEM768 + TLS 1.3 min."""
    source = (TERMINATOR_DIR / "main.go").read_text(encoding="utf-8")
    assert "0x11EC" in source  # IANA X25519MLKEM768 named group
    assert "CurvePreferences" in source
    assert "VersionTLS13" in source
    assert "X-QuantX-TLS-Group" in source


def test_loopback_terminator_header_accepted_in_terminator_mode() -> None:
    app = _RecordingApp()
    mw = HybridTLSEnforcementMiddleware(app, tls_enforcement="required", terminator_mode=True)
    _run(mw, _scope(("127.0.0.1", 5000), "X25519MLKEM768"))
    assert app.calls, "loopback terminator header must be accepted"


@pytest.mark.parametrize(
    ("client", "terminator_mode"),
    [
        (("203.0.113.9", 5000), True),  # remote peer: header never trusted
        (("127.0.0.1", 5000), False),  # mode off: header ignored
        (None, True),  # no peer info: fail closed
    ],
)
def test_header_not_trusted_outside_loopback_terminator_mode(
    client: Any, terminator_mode: bool
) -> None:
    app = _RecordingApp()
    mw = HybridTLSEnforcementMiddleware(
        app, tls_enforcement="required", terminator_mode=terminator_mode
    )
    _run(mw, _scope(client, "X25519MLKEM768"))
    assert not app.calls, "untrusted header must fail closed (400)"


def test_loopback_wrong_group_rejected_in_terminator_mode() -> None:
    app = _RecordingApp()
    mw = HybridTLSEnforcementMiddleware(app, tls_enforcement="required", terminator_mode=True)
    _run(mw, _scope(("127.0.0.1", 5000), "X25519"))
    assert not app.calls


def test_scope_tls_group_still_accepted_without_terminator() -> None:
    """Pre-existing scope population path is unchanged (Step 10)."""
    app = _RecordingApp()
    mw = HybridTLSEnforcementMiddleware(app, tls_enforcement="required")
    scope = _scope(("127.0.0.1", 5000), None)
    scope["tls_group"] = "X25519MLKEM768"
    _run(mw, scope)
    assert app.calls


@pytest.mark.skipif(
    shutil.which("go") is None or shutil.which("openssl") is None,
    reason="live handshake proof needs Go + openssl (terminator source pinned above)",
)
def test_live_handshake_hybrid_passes_classical_fails(tmp_path: Path) -> None:
    """Real sockets: hybrid client passes, classical client is refused."""
    subprocess.run(
        [
            "openssl",
            "req",
            "-x509",
            "-newkey",
            "ec",
            "-pkeyopt",
            "ec_paramgen_curve:P-256",
            "-nodes",
            "-keyout",
            str(tmp_path / "key.pem"),
            "-out",
            str(tmp_path / "cert.pem"),
            "-days",
            "1",
            "-subj",
            "/CN=localhost",
        ],
        check=True,
        capture_output=True,
        timeout=60,
    )
    binary = tmp_path / "quantx-tls-terminator"
    subprocess.run(
        ["go", "build", "-o", str(binary), "."],
        cwd=TERMINATOR_DIR,
        check=True,
        capture_output=True,
        timeout=300,
    )
    client_src = tmp_path / "client.go"
    client_src.write_text(
        "package main\n"
        'import ("crypto/tls";"fmt";"io";"net/http";"os";"time")\n'
        "func main(){\n"
        "mode:=os.Args[1]\n"
        "tr:=&http.Transport{TLSClientConfig:&tls.Config{InsecureSkipVerify:true,MinVersion:tls.VersionTLS13}}\n"
        'if mode=="hybrid"{tr.TLSClientConfig.CurvePreferences=[]tls.CurveID{tls.CurveID(0x11EC)}}else{tr.TLSClientConfig.CurvePreferences=[]tls.CurveID{tls.X25519}}\n'
        "c:=&http.Client{Transport:tr,Timeout:10*time.Second}\n"
        'r,err:=c.Get("https://127.0.0.1:18443/")\n'
        'if err!=nil{fmt.Println("HANDSHAKE_FAIL");return}\n'
        "defer r.Body.Close()\n"
        "b,_:=io.ReadAll(r.Body)\n"
        'fmt.Printf("OK %s\\n",string(b))\n'
        "}\n",
        encoding="utf-8",
    )
    stub = tmp_path / "stubapp.py"
    stub.write_text(
        "from http.server import BaseHTTPRequestHandler, HTTPServer\n"
        "class H(BaseHTTPRequestHandler):\n"
        "    def do_GET(self):\n"
        "        body=('group='+self.headers.get('X-QuantX-TLS-Group','none')).encode()\n"
        "        self.send_response(200); self.end_headers(); self.wfile.write(body)\n"
        "    def log_message(self,*a): pass\n"
        "HTTPServer(('127.0.0.1',18000),H).serve_forever()\n",
        encoding="utf-8",
    )
    import os
    import time

    app_proc = subprocess.Popen(
        ["python3", str(stub)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL
    )
    env = {
        **os.environ,
        "QUANTX_TLS_CERT": str(tmp_path / "cert.pem"),
        "QUANTX_TLS_KEY": str(tmp_path / "key.pem"),
        "QUANTX_TLS_ADDR": "127.0.0.1:18443",
        "QUANTX_APP_ADDR": "127.0.0.1:18000",
    }
    term_proc = subprocess.Popen(
        [str(binary)], env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL
    )
    try:
        time.sleep(2)
        hybrid = subprocess.run(
            ["go", "run", str(client_src), "hybrid"],
            capture_output=True,
            text=True,
            timeout=120,
        )
        assert "OK group=X25519MLKEM768" in hybrid.stdout, hybrid.stdout + hybrid.stderr
        classical = subprocess.run(
            ["go", "run", str(client_src), "classical"],
            capture_output=True,
            text=True,
            timeout=120,
        )
        assert "HANDSHAKE_FAIL" in classical.stdout, classical.stdout + classical.stderr
    finally:
        term_proc.terminate()
        app_proc.terminate()
