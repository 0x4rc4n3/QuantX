# QuantX

QuantX is a **crypto-agile, hybrid (classical + post-quantum) authentication
engine**, shipped as independently-publishable Python packages plus an
optional REST sidecar. A backend is not coded per deployment: it is chosen
from a menu of parts in one `quantx.yaml`, checked by one fail-closed
validator, and composed from small components behind typed Layer 0
contracts.

**PQC backend (D-006), stated plainly:** post-quantum primitives come from
pyca `cryptography` (`>=48,<51`, D-010) — ML-KEM and ML-DSA. SLH-DSA is
blocked and no substitute library is used. Production private keys live in
an HSM or KMS (D-008); `cryptography` performs verification and public-key
work, and resident keys are used through `signer_for`/`decapsulator_for`,
never returned.

> **Honest status (P6/P7).** QuantX is implemented and test-passing
> (252 tests, strict mypy, gating CI), but it is **not production-ready,
> audited, or independently reviewed**. See
> [`docs/IMPLEMENTATION_STATUS.md`](docs/IMPLEMENTATION_STATUS.md) for
> verified evidence and the still-open items (golden vectors, conformance
> suites, vendor verification, factory/builder, legal, independent review).

## Quickstart — Recipe A

```python
from quantx_session.default_setup import default_setup

issuer, orchestrator, _ = default_setup()   # classical + PQC hybrid defaults
record = issuer.issue(role_id="session-auth", subject_id="alice@example.com")
orchestrator.start(challenge_id=record.challenge_id, identity_key="alice@example.com")
token = orchestrator.finish(challenge_id=record.challenge_id, signed_response=...)
assert orchestrator.validate(token) is True
```

The four-call flow is `default_setup() → start() → finish() → validate()`
(`docs/03-user-stories-and-flows.md`). An end-to-end demo test lives at
`packages/quantx-session/tests/test_default_setup_end_to_end_demo.py`.

## Repository layout

| Part | What it is |
|---|---|
| `packages/quantx-core` | Layer 0 interfaces + reference implementations |
| `packages/quantx-crypto-adapters` | Layer 1 classical/PQC adapters (pyca) |
| `packages/quantx-combiners` | Layer 2 hybrid signature/KEM combiners *(gated)* |
| `packages/quantx-registry` | Layer 3 algorithm registry + signed config *(gated)* |
| `packages/quantx-session` | Layer 4 challenge/session orchestration |
| `packages/quantx-authenticator` | Layer 5 TOTP/HOTP/push second factors |
| `packages/quantx-wallet` | Layers 6–7 custody, backup codes, device linking *(backends gated)* |
| `packages/quantx-threshold` | Layer 8 threshold governance *(gated)* |
| `packages/quantx-zkp` | Layer 9 Merkle membership proofs; anonymous proofs interface-only *(gated)* |
| `packages/quantx-compliance` | Layer 10 CryptoBOM, scanners, TLS inspection |
| `service/` | Optional FastAPI REST sidecar + `quantx` CLI (only containerized part, D-013) |
| `factory/` | Private per-client slice factory — never published (D-011) |
| `docs/` | Requirements/architecture set, decisions, ADRs, status |

## Development

The repo is a [uv](https://docs.astral.sh/uv/) workspace (11 members) with
a single committed lockfile. From a clean checkout:

```bash
uv sync --frozen --all-packages --all-extras
uv run ruff check .
uv run black --check .
uv run mypy packages service tests
uv run pytest -q
```

CI fails closed: every gate above (plus bandit and pip-audit) must pass.
Python 3.11+ is required (D-010).

## Documentation map

- Start here for status: [`docs/IMPLEMENTATION_STATUS.md`](docs/IMPLEMENTATION_STATUS.md)
- Full requirements/architecture set: [`docs/00-index.md`](docs/00-index.md)
- Build contract & precedence rules: [`BUILD_INSTRUCTIONS.md`](BUILD_INSTRUCTIONS.md)
- Builder handoff: [`AI_BUILDER_HANDOFF.md`](AI_BUILDER_HANDOFF.md)
- Completeness audit (open items S-002…S-017): [`SPEC_COMPLETENESS_AUDIT.md`](SPEC_COMPLETENESS_AUDIT.md)
- One-page plan & decisions D-001…D-017: [`FINAL_PLAN.md`](FINAL_PLAN.md)
- Review gates: [`docs/adr/`](docs/adr/) — every gated component remains
  **UNREVIEWED** until an independent reviewer signs off there (P7).

## Non-negotiable principles

- **P6.** No docstring claims a capability the code doesn't have.
- **P7.** Nothing is called "production-ready", "audited", or "reviewed"
  until it actually has been, by someone other than the author.

## License

Private framework; clients receive generated source slices only (D-011).
Legal terms are still open (S-014) — see `docs/16-delivery-and-factory.md`.
