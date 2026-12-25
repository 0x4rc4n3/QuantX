# QuantX Implementation Status

**Last verified:** 2026-12-25 · **Environment:** Python 3.12, `cryptography` 50.0.2 (pyca, D-006/D-010), uv workspace from committed `uv.lock`
**Companion docs:** `AI_BUILDER_HANDOFF.md`, `SPEC_COMPLETENESS_AUDIT.md`, `FINAL_PLAN.md`

> **Status in one paragraph.** QuantX is implemented and test-passing, but it is
> **not** production-ready, audited, or independently reviewed (principles P6/P7).
> Layers 0–10 and the REST sidecar exist as real code with 316 passing tests.
> The remaining gaps are conformance suites, vendor-claim
> verification, the factory/builder, legal review, and independent security
> review of the gated components. This file is the implementation-status
> report required by `BUILD_INSTRUCTIONS.md` §8.7; update it whenever
> implementation state changes.

## What exists

| Area | Code | Tests | Notes |
|---|---|---|---|
| Layer 0 — `quantx-core` | 26 files | 23 | Interfaces, in-memory impls, Redis KV store (fail-closed, SR-4) |
| Layer 1 — `quantx-crypto-adapters` | 10 files | 73 | Ed25519, ECDSA P-256, X25519; ML-KEM-768/1024, ML-DSA-65/87 via pyca. SLH-DSA blocked per D-006 — no adapter exists, by design |
| Layer 2 — `quantx-combiners` | 9 files | 22 | Signature/KEM combiners, wire formats, HKDF binding (SR-1, SR-7). **Gated — ADR review required** |
| Layer 2 golden vectors (S-002) | `tests/golden_vectors.json` | 39 | Frozen real-key signature/KEM vectors + HKDF known-answers + malformed classes, parsed through the real combiners. See "Resolved" below |
| Layer 0/1 conformance + Recipes A/B/C (S-015/D-014) | `tests/conformance/` | 25 | Shared conformance checks over every shipped impl/adapter; Recipe A full flow, Recipe B fail-closed posture + swap point, Recipe C PQC-only flow + downgrade rejection |
| Layer 3 — `quantx-registry` | 5 files | 11 | Algorithm registry, signed config. **Gated — ADR review required** |
| Layer 4 — `quantx-session` | 6 files | 10 | Challenge issuance, orchestration, `default_setup()` Recipe A end-to-end demo passes |
| Layer 5 — `quantx-authenticator` | 5 files | 10 | TOTP, HOTP, push (SR-5, SR-11) |
| Layers 6–7 — `quantx-wallet` | 12 files | 24 | KeyWallet, encrypted-file/OS-keychain/HSM-PKCS#11/AWS-KMS/GCP-KMS backends, backup codes, device linking (SR-6, SR-9, SR-11). **Backends gated — ADR review required** |
| Layer 8 — `quantx-threshold` | 4 files | 6 | Threshold policy/manager, duplicate-key rejection (SR-12). **Gated — ADR review required** |
| Layer 9 — `quantx-zkp` | 4 files | 9 | Merkle tree + membership proof (SR-2). `AnonymousProofBackend` is interface-only and raises `NotImplementedError` (D-003). **Gated — ADR review required** |
| Layer 10 — `quantx-compliance` | 7 files | 21 | CryptoBOM, scanners, TLS trust tagging, disclaimers (SR-13, SR-15) |
| Service sidecar | 23 files | 28 | FastAPI REST (`/challenge`, `/session`, `/verify`), CLI, hybrid-TLS middleware, config validation |
| Root security suite | — | 15 | SR-01 … SR-15 end-to-end tests in `tests/security/` |

**Totals:** 111 source files under `packages/*/src` + 23 under `service/src`; **316 tests passing** (252 baseline + 39 S-002 golden-vector tests + 25 S-015 conformance/recipe tests).

## Verification evidence (2026-12-25, clean-room)

From a deleted environment, exactly as CI runs it:

```bash
uv sync --frozen --all-packages --all-extras
uv run ruff check .                       # All checks passed
uv run black --check .                    # 222 files unchanged
uv run mypy packages service tests        # Success: no issues in 207 files (strict)
uv run pytest -q                          # 316 passed
uv run bandit -r packages service -ll     # No issues identified
uv run pip-audit --strict -r <reqs>       # No known vulnerabilities
```

Real PQC was exercised directly (not mocked): ML-KEM-768
encapsulate/decapsulate and ML-DSA-65 sign/verify succeed under
`cryptography` 50.0.2. GitHub Actions (`test` 3.11/3.12 + `security`) passes
on the fail-closed-baseline PR.

**Daily health monitoring:** `.github/workflows/ci.yml` now also runs on a
`schedule` trigger (daily 06:00 UTC, plus `workflow_dispatch`) against
`main`, so dependency/lockfile drift surfaces within 24h even without new
commits; a failing scheduled run fails the `main` checks and notifies
watchers. Note GitHub auto-disables schedules after 60 days of inactivity.
A Manus scheduled task additionally reports main/PR CI health daily
(report-only; never merges or pushes).

## Resolved since the scaffold audits

- **`rotation_state` / AAD field list** (was open in `FINAL_PLAN.md` and
  `docs/INFERENCE_TRIAGE.md`): implemented in
  `quantx_wallet/vault_metadata.py` as `{active, retired, revoked}` with the
  metadata authenticated in AEAD AAD (SR-9) — matching the triage proposal.
- **Reproducible installs:** uv workspace + committed `uv.lock`; CI installs
  with `--frozen`. No manual ordered installs remain.
- **CI fails closed:** no `|| true` fallbacks; every gate must pass.
- **Golden vectors (S-002, V2 §11):** `packages/quantx-combiners/tests/golden_vectors.json`
  holds frozen real-key vectors generated by an independent struct-only
  builder (not QuantX encoders): Ed25519/ECDSA-P256/ML-DSA-65 signatures for
  each mode against the D-009 payload, X25519/ML-KEM-768/hybrid KEM containers,
  one- and two-component HKDF known-answers (the §11 smoke value
  `eb43f2e0…e025` independently recomputed and pinned), substitution/order
  sensitivity, and 15 signature + 14 KEM malformed-input classes.
  `test_golden_vectors.py` (39 tests) parses every container with the real
  parser, verifies/decapsulates through the real combiners, checks
  cross-role replay rejection, and recomputes HKDF independently.
  Honest determinism limits: Ed25519 and the fixed-ephemeral X25519 vector
  are byte-exact; ECDSA/ML-DSA (randomized in `cryptography` 50.0.2) and
  ML-KEM encapsulation are verify/decapsulate-only — frozen bytes are never
  re-signed or re-encapsulated for comparison. Interoperability against a
  second independent implementation remains future work (S-002 not fully
  closed on that leg).

- **Conformance suites + Recipes A/B/C in CI (S-015/D-014, Step 5):** `tests/conformance/` (25 tests) — shared Layer-0 contract checks (KV incl. SR-3 cap, replay SR-11, rate-limit SR-5, JCS determinism SR-8, clock SR-14) run against InMemory + Redis-fake stores; all 7 shipped adapters round-trip with FR-0.1 fail-closed verify/decapsulate; SLH-DSA absence asserted (D-006). Recipe A: example config validates/loads and the full hybrid session flow passes. Recipe B: production example is well-formed but wiring fails closed without resolvable Redis/PKCS#11 refs (no silent memory fallback); E7 production memory/software-custody refusal and signed-registry-by-default (FR-3.3) proven; A→B swap point demonstrated with zero component changes. Recipe C: PQC-only session flow passes and classical downgrade is rejected. Real Redis/HSM/vendor verification remains S-016; options used only via real backends stay `gated` per D-014.

## Still open (unchanged — do not weaken)

| Item | Reference | Owner needed |
|---|---|---|
| Second-implementation interoperability vectors (S-002 remaining leg) | S-002 | Engineering |
| Conformance for non-Layer-0/1 interfaces (wallet backends, session gates) | S-015 (remainder) | Engineering |
| Factory file-level specs; builder UI update (still exports stale `wrapped_seed` custody, lacks `aws_kms`/`gcp_kms`) | S-013, S-015 | Engineering |
| Vendor-claim verification (AWS/GCP KMS PQC, PKCS#11 modules, Vault) against vendor docs + real accounts | S-016 | Engineering + vendor accounts |
| Hybrid TLS group enforcement/readback proof in the Python/OpenSSL stack, or shipped terminator | S-017 | Engineering |
| Independent security review + ADR sign-offs for all gated components | `docs/adr/` | Independent reviewer (author cannot self-sign, P7) |
| Licence, NDA, escrow, export-control, trademark | S-014 | Lawyer |

## Claim discipline

Per P6/P7: passing tests and clean static checks are evidence of
implementation, not of audit or production-readiness. No component in this
repository may be described as "production-ready", "audited", or "reviewed"
until its ADR sign-off exists. The `*.py.md` specification files remain in
the tree as the historical build specifications; the corresponding `.py`
files are the implementation. Where they disagree, `BUILD_INSTRUCTIONS.md`
§2 precedence applies and the disagreement must be recorded here.
