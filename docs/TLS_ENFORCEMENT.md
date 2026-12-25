# Hybrid TLS Enforcement (S-017, D-016)

**Question.** Can the Python/OpenSSL stack QuantX ships restrict negotiated
TLS 1.3 key-exchange groups to the required hybrid group
(`X25519MLKEM768`) and read back the negotiated group from the live
connection, as D-016 requires before `tls_enforcement: required` starts?

**Verdict.** No — not with the stack as shipped. Stdlib `ssl` in this
environment is OpenSSL 3.0.13 and exposes no group restriction or
negotiated-group readback API at all; uvicorn adds no `tls_group` to the
ASGI scope; and `cmd_run` currently starts uvicorn over plain HTTP with
no `ssl_context`. The middleware itself is correct and fail-closed, but
nothing populates the value it checks. Step 10 therefore does three
things: it pins the middleware's behavior with tests, it adds a startup
capability probe that refuses `tls_enforcement: required` on stacks that
cannot enforce, and it records the remaining terminator work precisely.
No enforcement was weakened, and no handshake claim is made that was not
measured.

## What was measured (2026-12-25, this environment)

The probe environment is Python 3.12.3 with stdlib `ssl` reporting
`OpenSSL 3.0.13 30 Jan 2024`. `dir(ssl.SSLContext)` contains no attribute
with "group" in its name: there is no `groups` setter, no `set_groups`,
and no negotiated-group getter. Group restriction in CPython's `ssl`
module is simply absent at this version, so capability (a) restriction
and capability (b) readback both fail by construction, and
`probe_tls_capability()` reports `capable=False` with a refusal reason
naming both missing capabilities. That verdict is asserted by
`service/tests/test_tls_enforcement_s017.py` against the live stdlib
surface, so a future Python that gains real group APIs will flip the
probe — and this document must then be updated in the same change.

Separately, `cryptography` 50.0.2 (pyca, D-006/D-010) bundles OpenSSL
4.0.3, which does negotiate `X25519MLKEM768` — but pyca exposes no TLS
server API in Python, so its OpenSSL cannot terminate QuantX connections
or report negotiated groups to the ASGI layer. The capability exists in
a library QuantX cannot use for TLS serving; it does not rescue the
shipped stack.

## What the middleware does today

`HybridTLSEnforcementMiddleware` (`service/.../hybrid_tls_enforcement.py`)
runs before the application under `tls_enforcement: required`. For HTTP
scopes it reads `scope["tls_group"]` or the nested
`scope["tls"]["group"]`, lowercases it, and rejects with HTTP 400 unless
it is one of `x25519mlkem768`, `x25519_mlkem768`, or `x25519-mlkem768`.
Missing, empty, classical-only (`x25519`), non-dict `tls` info, and every
other value are rejected; enforcement off and non-HTTP scopes pass
through untouched. Step 10 adds the first direct tests of this component
(17 tests in `test_tls_enforcement_s017.py`): the middleware previously
had no test coverage at all, which is how the unpopulated-scope gap
survived unnoticed. The fail-closed direction is the important property:
with enforcement required and no group information — today's real-world
state under uvicorn — every request is rejected rather than served.

## The startup gate

`quantx_service/tls_capability.py` probes the running stack by attribute
detection (never version-string guessing): restriction is credited only
for a groups setter-style API, readback only for a getter-style API, and
`capable` requires both. `cmd_run` now evaluates the probe whenever the
config sets `tls_enforcement: required` and exits 3 with the refusal
reason before uvicorn starts. Production configs already require
`tls_enforcement: required` (validator E7), so a production Recipe B/C
deployment on this stack now fails at startup with an actionable message
instead of starting a plain-HTTP server that rejects everything or —
worse — being "fixed" by flipping enforcement off. Dev/staging with
`tls_enforcement: off` are unaffected.

## What remains (the D-016 terminator path)

Per D-016 point 4, when the Python stack cannot restrict and read back,
the image ships a TLS terminator QuantX controls, in the same image,
passing the negotiated group over a local socket. Concretely, remaining
work is: (1) build an `SSLContext` (or terminator process) that restricts
groups to `X25519MLKEM768` — e.g. a future CPython with group APIs, or a
bundled OpenSSL-based terminator; (2) populate `scope["tls_group"]` from
the live connection (uvicorn `ssl_context` wiring or the terminator's
local socket, authenticated as local IPC — never a proxy header, per
D-016 point 1 and the validator's proxy-trust refusal); (3) an
end-to-end handshake test showing a classical-only client is rejected
and a hybrid client passes. Until (1)–(3) land, `tls_enforcement:
required` on the plain Python stack is a startup refusal by design, and
SR-13 enforcement claims must not be made for deployments on it.

## References

[1]: https://docs.python.org/3/library/ssl.html "ssl — TLS support - Python 3 documentation"
