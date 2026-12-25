# QuantX Implementation Status

**Last verified:** 2026-12-25 · **Environment:** Python 3.12, `cryptography` 50.0.2 (pyca, D-006/D-010), uv workspace from committed `uv.lock`
**Companion docs:** `AI_BUILDER_HANDOFF.md`, `SPEC_COMPLETENESS_AUDIT.md`, `FINAL_PLAN.md`

> **Status in one paragraph.** QuantX is implemented and test-passing, but it is
> **not** production-ready, audited, or independently reviewed (principles P6/P7).
> Layers 0–10 and the REST sidecar exist as real code with 363 passing tests.
> The remaining gaps are vendor backend implementation + real-account proof,
> the D-016 TLS terminator, the factory slicer/generator implementation,
> legal review, and independent security review of the gated components.
> This file is the implementation-status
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
| Wallet/session conformance (S-015 remainder, Step 6) | `tests/conformance/test_wallet_session_conformance.py`, `wallet_fakes.py` | 9 | Encrypted-file/OS-keychain/HSM/AWS-KMS/GCP-KMS contract shape via fakes (API contract only, not vendor support); session gates TOTP/HOTP, push, backup codes, device linking, threshold |
| Interop leg (S-002, Step 7) | `tests/conformance/independent_crypto.py`, `test_interop_vectors.py` | 7 | Stdlib-only RFC 8032 Ed25519 verification + RFC 5869 HKDF as a second implementation, validated against RFC test vectors; parses real containers independently. No independent FIPS 204/203 implementation — ML-DSA/ML-KEM interop still limited |
| Factory specs + builder reconciliation (S-013, Step 8) | `factory/FACTORY_SPECS.md`, `factory/builder/quantx-builder-v2.html` | 7 | File-level factory specs (SLICE-1…7, manifest discipline; factory stays private per D-011, slicer/generator not yet implemented). Builder v2 custody now matches the validator: `aws_kms`/`gcp_kms` added with `key_id_ref` (E5), E8 error on `aws_kms`+PQC, W11 warning on `gcp_kms`+ML-KEM; stale `wrapped_seed`/`pqc_key_storage` export removed (no such validator field). Builder v1 marked superseded |
| Vendor-claim verification (S-016, Step 9) | `docs/VENDOR_VERIFICATION.md`, D-008 correction, CI trigger fix | 7 | Vendor-documentation evidence (no accounts used): AWS KMS documents `ML_DSA_44/65/87` + `ML_KEM_512/768/1024`; GCP Cloud KMS ML-DSA-65/ML-KEM are Preview; PKCS#11 v3.2 defines `CKM_ML_DSA`/ML-KEM (module-dependent); Azure still no PQC key types; Vault refs-only stands. D-008 table corrected; E8/backend refusals stay fail-closed until `AwsKmsBackend` implements PQC + real-account smoke passes. CI now gates stacked PRs (previously PRs to non-`main` bases ran no checks) |
| Hybrid TLS capability probe + middleware tests (S-017, Step 10) | `service/src/quantx_service/tls_capability.py`, `docs/TLS_ENFORCEMENT.md` | 17 | Measured: stdlib `ssl` (OpenSSL 3.0.13) has **no** group restriction/readback API; uvicorn adds no `tls_group` scope key; `cmd_run` served plain HTTP. Middleware itself is fail-closed but its input was populated by nothing (and it had zero tests). New probe refuses startup for `tls_enforcement: required` on incapable stacks (exit 3, D-016 message); 17 tests pin probe honesty + middleware accept/reject matrix + startup refusal. Real enforcement still needs the D-016 in-image terminator (remaining work) |
| Layer 3 — `quantx-registry` | 5 files | 11 | Algorithm registry, signed config. **Gated — ADR review required** |
| Layer 4 — `quantx-session` | 6 files | 10 | Challenge issuance, orchestration, `default_setup()` Recipe A end-to-end demo passes |
| Layer 5 — `quantx-authenticator` | 5 files | 10 | TOTP, HOTP, push (SR-5, SR-11) |
| Layers 6–7 — `quantx-wallet` | 12 files | 24 | KeyWallet, encrypted-file/OS-keychain/HSM-PKCS#11/AWS-KMS/GCP-KMS backends, backup codes, device linking (SR-6, SR-9, SR-11). **Backends gated — ADR review required** |
| Layer 8 — `quantx-threshold` | 4 files | 6 | Threshold policy/manager, duplicate-key rejection (SR-12). **Gated — ADR review required** |
| Layer 9 — `quantx-zkp` | 4 files | 9 | Merkle tree + membership proof (SR-2). `AnonymousProofBackend` is interface-only and raises `NotImplementedError` (D-003). **Gated — ADR review required** |
| Layer 10 — `quantx-compliance` | 7 files | 21 | CryptoBOM, scanners, TLS trust tagging, disclaimers (SR-13, SR-15) |
| Service sidecar | 23 files | 28 | FastAPI REST (`/challenge`, `/session`, `/verify`), CLI, hybrid-TLS middleware, config validation |
| Root security suite | — | 15 | SR-01 … SR-15 end-to-end tests in `tests/security/` |

**Totals:** 111 source files under `packages/*/src` + 24 under `service/src`; **363 tests passing** (252 baseline + 39 S-002 golden-vector tests + 25 S-015 conformance/recipe tests + 9 Step-6 wallet/session conformance + 7 Step-7 interop + 7 Step-8 builder-consistency + 7 Step-9 vendor-verification + 17 Step-10 TLS tests).

## Verification evidence (2026-12-25, clean-room)

From a deleted environment, exactly as CI runs it:

```bash
uv sync --frozen --all-packages --all-extras
uv run ruff check .                       # All checks passed
uv run black --check .                    # 230 files unchanged
uv run mypy packages service tests        # Success: no issues in 215 files (strict)
uv run pytest -q                          # 363 passed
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

- **Wallet/session conformance (S-015 remainder, Step 6):** `tests/conformance/test_wallet_session_conformance.py` (9 tests) + `wallet_fakes.py` — encrypted-file, OS-keychain, HSM, AWS KMS, and GCP KMS backends exercised against the wallet contract shape; session gates (TOTP/HOTP, push, backup codes, device linking, threshold) conformance-checked. Explicit behavior pinned: `EncryptedFileBackend` refuses resident signer/generate via `NotImplementedError`; resident backends reject raw export via `KeyNotExportableError`; unavailable backends raise `BackendUnavailableError`; AWS KMS ML-KEM rejected. External fakes establish API contract only, not vendor support.

- **Interop leg (S-002, Step 7):** `tests/conformance/independent_crypto.py` — stdlib-only RFC 8032 Ed25519 verification and RFC 5869 HKDF, validated against RFC test vectors; `test_interop_vectors.py` (7 tests) parses real signature/KEM containers with an independent parser and verifies through the second implementation. The Ed25519 verifier uses non-constant-time Python big-int arithmetic and is test-only. No independent FIPS 204/203 implementation was attempted, so ML-DSA/ML-KEM interoperability remains limited; S-002 is not fully closed on that leg.

- **Factory specs + builder reconciliation (S-013, Step 8):** `factory/FACTORY_SPECS.md` specifies the private factory at file level (slicer closure/leak-check, generator wiring/schema/SBOM, reproducible release build, manifest with review-status discipline per P7) — specs only; the slicer/generator are not implemented and every slice remains `unreviewed`. Builder v2 reconciled to the real validator: custody options now include `aws_kms`/`gcp_kms` (D-008) with required `key_id_ref` (E5), builder error on `aws_kms`+PQC (E8), warning on `gcp_kms`+ML-KEM (W11); the stale `custody.pqc_key_storage: wrapped_seed` export removed (no such validator field; PQC seed custody is expressed by the backend choice — D-007 `key_format` tags for software custody, resident-only for D-008 backends). Builder v1 marked superseded. `tests/conformance/test_factory_builder_consistency.py` (7 tests) pins builder↔validator custody parity so they cannot drift again.

- **Vendor-claim verification (S-016, Step 9):** `docs/VENDOR_VERIFICATION.md` records vendor-documentation evidence gathered 2026-12-25 (no vendor accounts or hardware used). AWS KMS documents ML-DSA key specs `ML_DSA_44/65/87` (`ML_DSA_SHAKE_256`, FIPS 140-3 L3 HSMs, RAW ≤4 KB / EXTERNAL_MU) and ML-KEM specs `ML_KEM_512/768/1024` (`ENCAPSULATE_DECAPSULATE`; not in China Regions) — contradicting D-008's original "no ML-KEM key type" row. Google Cloud KMS documents ML-DSA-65 + SLH-DSA signatures and ML-KEM-768/1024 + X-Wing KEMs, both under Preview ("as is") banners. PKCS#11 v3.2 defines `CKM_ML_DSA`/ML-KEM mechanisms; module support varies (Thales Luna HSM 7, wolfPKCS11 documented; no PQC module tested here). Azure Key Vault/Managed HSM still document no PQC key types; Vault remains secret-references-only. D-008's table is corrected accordingly, but **no behavior changes**: `AwsKmsBackend` still hardcodes `RSASSA_PSS_SHA_256` and refuses ML-KEM, validator E8 still rejects `aws_kms`+PQC, W11 still warns on `gcp_kms`+ML-KEM — now correctly attributed to QuantX's unimplemented backend rather than vendor absence. `tests/conformance/test_vendor_verification.py` (7 tests) pins the evidence, the corrected attribution, the fail-closed refusals, and the CI trigger fix. Separately, `.github/workflows/ci.yml` triggers were broadened (`push` to all branches, `pull_request` to any base): stacked PRs previously ran **no CI at all** because the workflow only triggered on PRs to `main`; the one red `main` run predates PR #1's formatting fixes.

- **Hybrid TLS capability + startup gate (S-017, Step 10):** `docs/TLS_ENFORCEMENT.md` records measured stack facts (2026-12-25): stdlib `ssl` is OpenSSL 3.0.13 with **no** group-restriction or negotiated-group-readback API (`dir(ssl.SSLContext)` has no group attribute); pyca's bundled OpenSSL 4.0.3 negotiates `X25519MLKEM768` but exposes no Python TLS server API; uvicorn populates no `tls_group` ASGI scope key; `cmd_run` started plain HTTP with no `ssl_context`. `HybridTLSEnforcementMiddleware` was fail-closed but its input was populated by nothing and it had zero tests. Step 10 adds `quantx_service/tls_capability.py` (attribute-based probe; `capable` requires restriction + readback) and gates `cmd_run`: `tls_enforcement: required` on an incapable stack exits 3 with a D-016 terminator message before any server starts (production E7 configs therefore fail loudly instead of serving unenforced). `service/tests/test_tls_enforcement_s017.py` (17 tests) pins probe honesty against the live stdlib surface, the middleware accept/reject matrix (missing/classical/non-dict rejected; hybrid spellings + nested `tls.group` accepted; off/non-HTTP passthrough), and the `main(["run", ...])` refusal. Remaining S-017 work is the D-016 in-image terminator + scope population + handshake proof; no SR-13 enforcement claim is made for plain-stack deployments.

## Still open (unchanged — do not weaken)

| Item | Reference | Owner needed |
|---|---|---|
| Independent FIPS 204/203 interoperability implementation (Ed25519/HKDF leg done, Step 7) | S-002 | Engineering |
| Factory slicer/generator implementation per `factory/FACTORY_SPECS.md` (specs + builder done, Step 8) | S-013 | Engineering |
| AWS KMS PQC backend implementation (`ML_DSA_*`/`ML_KEM_*`) + real-account smoke tests; GCP Preview re-check; PQC PKCS#11 module test (vendor-doc evidence done, Step 9) | S-016 | Engineering + vendor accounts |
| D-016 TLS terminator: group-restricting `SSLContext`/terminator + `tls_group` scope population + handshake proof (probe + startup gate done, Step 10) | S-017 | Engineering |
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
