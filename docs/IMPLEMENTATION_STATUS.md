# QuantX Implementation Status

**Last verified:** 2026-12-25 · **Environment:** Python 3.12, `cryptography` 50.0.2 (pyca, D-006/D-010), uv workspace from committed `uv.lock`
**Companion docs:** `AI_BUILDER_HANDOFF.md`, `SPEC_COMPLETENESS_AUDIT.md`, `FINAL_PLAN.md`

> **Status in one paragraph.** QuantX is implemented and test-passing, but it is
> **not** production-ready, audited, or independently reviewed (principles P6/P7).
> Layers 0–10 and the REST sidecar exist as real code with 397 passing tests.
> All engineering items S-002, S-013, S-016 (implementation), and S-017 are now
> implemented and locally verified, including a Go-stdlib FIPS 203/204 interop
> leg, a working factory slicer/generator, an AWS KMS PQC backend (fake-tested;
> real-account proof still pending), and a live-proven hybrid TLS terminator.
> The remaining gaps are external by nature: real vendor-account proof,
> independent security review/ADR sign-off, and legal review.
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
| Interop leg (S-002, Steps 7 + remaining-work) | `tests/conformance/independent_crypto.py`, `test_interop_vectors.py`; `tests/conformance/go_interop/main.go`, `interop_vectors.json`, `test_pqc_interop_vectors.py` | 7 + 11 | Stdlib-only RFC 8032 Ed25519 verification + RFC 5869 HKDF as a second implementation, validated against RFC test vectors; parses real containers independently. **Now closed on the PQC leg too:** a Go stdlib (`crypto/mlkem`, `crypto/mldsa`) generator emits frozen FIPS 203/204 vectors (ML-KEM-768/1024, ML-DSA-65/87) parsed through the QuantX pyca adapters — a genuinely independent implementation. Public keys are deterministic from fixed seeds; ciphertexts/signatures are randomized, so their bytes differ on regeneration (documented in the generator) |
| Factory (S-013, Steps 8 + remaining-work) | `factory/FACTORY_SPECS.md`, `factory/builder/quantx-builder-v2.html`; `factory/slicer/`, `factory/generator/`, `factory/release/` | 7 + 8 | File-level factory specs (SLICE-1…7, manifest discipline; factory stays private per D-011). **Slicer/generator now implemented:** dependency closure, leak-check (option-vocabulary scrubbing incl. shared-reference handling), narrowed schema, frozen wiring, SBOM, reproducible build + rebuild helper. Recipe A slice builds as 89 source files with no leaks, byte-identical on rebuild, and imports/runs (ML-DSA-65) under uv. Builder v2 custody matches the validator: `aws_kms`/`gcp_kms` with `key_id_ref` (E5); `aws_kms`+PQC is now gated warning W12 (backend implemented; real-account proof pending), W11 on `gcp_kms`+ML-KEM. Every slice remains `unreviewed` until independent review (P7) |
| Vendor-claim verification + AWS KMS PQC backend (S-016, Steps 9 + remaining-work) | `docs/VENDOR_VERIFICATION.md`, D-008 correction, CI trigger fix; `packages/quantx-wallet/src/quantx_wallet/backends/aws_kms_backend.py`, `scripts/aws_kms_pqc_smoke.py` | 7 + backend suite | Vendor-documentation evidence (no accounts used): AWS KMS documents `ML_DSA_44/65/87` + `ML_KEM_512/768/1024`; GCP Cloud KMS ML-DSA-65/ML-KEM are Preview; PKCS#11 v3.2 defines `CKM_ML_DSA`/ML-KEM (module-dependent); Azure still no PQC key types; Vault refs-only stands. D-008 table corrected. **Backend now implemented:** ML-DSA-65/87 generation + `ML_DSA_SHAKE_256` signing (`KeySpec=ML_DSA_65/87`, `KeyUsage=SIGN_VERIFY`), ML-KEM-768/1024 generation + encapsulate/decapsulate (`KeySpec=ML_KEM_768/1024`, `KeyUsage=ENCAPSULATE_DECAPSULATE`), per-instance key registry, fail-closed on unknown keys. Fake-based tests prove API shape only — **not** live AWS behavior. `scripts/aws_kms_pqc_smoke.py` (opt-in `QUANTX_AWS_SMOKE=1`) is the real-account proof path and has not been run (no credentials). Validator E8 → gated warning W12 ("real-account proof pending"); GCP ML-KEM keeps W11 Preview warning. CI gates stacked PRs |
| Hybrid TLS probe, gate, and terminator (S-017, Steps 10 + remaining-work) | `service/src/quantx_service/tls_capability.py`, `docs/TLS_ENFORCEMENT.md`; `service/terminator/main.go`, `service/tests/test_tls_terminator_s017.py` | 17 + 8 | Measured: stdlib `ssl` (OpenSSL 3.0.13) has **no** group restriction/readback API; uvicorn adds no `tls_group` scope key. Probe refuses startup for `tls_enforcement: required` on incapable stacks (exit 3, D-016 message). **D-016 terminator now implemented:** Go TLS 1.3 reverse proxy pinned to `X25519MLKEM768` (IANA 0x11EC), ASGI loopback-only group-header trust, CLI startup integration behind `tls_terminator` config or `QUANTX_TLS_TERMINATOR=1` (forces uvicorn loopback bind). Live proof in this environment: hybrid client succeeds with group readback; classical client handshake fails. Plain-stack deployments still make no SR-13 enforcement claim |
| Layer 3 — `quantx-registry` | 5 files | 11 | Algorithm registry, signed config. **Gated — ADR review required** |
| Layer 4 — `quantx-session` | 6 files | 10 | Challenge issuance, orchestration, `default_setup()` Recipe A end-to-end demo passes |
| Layer 5 — `quantx-authenticator` | 5 files | 10 | TOTP, HOTP, push (SR-5, SR-11) |
| Layers 6–7 — `quantx-wallet` | 12 files | 24 | KeyWallet, encrypted-file/OS-keychain/HSM-PKCS#11/AWS-KMS/GCP-KMS backends, backup codes, device linking (SR-6, SR-9, SR-11). **Backends gated — ADR review required** |
| Layer 8 — `quantx-threshold` | 4 files | 6 | Threshold policy/manager, duplicate-key rejection (SR-12). **Gated — ADR review required** |
| Layer 9 — `quantx-zkp` | 4 files | 9 | Merkle tree + membership proof (SR-2). `AnonymousProofBackend` is interface-only and raises `NotImplementedError` (D-003). **Gated — ADR review required** |
| Layer 10 — `quantx-compliance` | 7 files | 21 | CryptoBOM, scanners, TLS trust tagging, disclaimers (SR-13, SR-15) |
| Service sidecar | 23 files | 28 | FastAPI REST (`/challenge`, `/session`, `/verify`), CLI, hybrid-TLS middleware, config validation |
| Root security suite | — | 15 | SR-01 … SR-15 end-to-end tests in `tests/security/` |

**Totals:** 111 source files under `packages/*/src` + 24 under `service/src` + factory tooling + Go terminator/interop generator; **397 tests passing** (363 through Step 10 + 11 S-002 Go-interop vector tests + 8 S-013 factory tests + 8 S-017 terminator tests + 7 additional AWS-backend/wiring tests folded into existing suites).

## Verification evidence (2026-12-25, clean-room)

From a deleted environment, exactly as CI runs it:

```bash
uv sync --frozen --all-packages --all-extras
uv run ruff check .                       # All checks passed
uv run black --check .                    # 246 files unchanged
uv run mypy packages service tests factory scripts  # Success: no issues in 231 files (strict)
uv run pytest -q                          # 397 passed
uv run bandit -r packages service factory scripts -ll  # 0 medium/high (529 low)
uv run pip-audit --strict -r <reqs>       # No known vulnerabilities
gofmt -l service/terminator tests/conformance/go_interop  # (no output)
go vet ./... (terminator + interop generator); go build   # OK
```

Real PQC was exercised directly (not mocked): ML-KEM-768
encapsulate/decapsulate and ML-DSA-65 sign/verify succeed under
`cryptography` 50.0.2, and ML-KEM-768/1024 + ML-DSA-65/87 vectors generated by
Go's standard library parse and verify through the QuantX adapters. The Go TLS
terminator was live-proven in this environment (hybrid client accepted with
`X25519MLKEM768` readback; classical client handshake rejected). GitHub
Actions (`test` 3.11/3.12 + `security`) must pass on the remaining-work PR
before merge to `main`.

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

- **Interop leg (S-002, Steps 7 + remaining-work):** `tests/conformance/independent_crypto.py` — stdlib-only RFC 8032 Ed25519 verification and RFC 5869 HKDF, validated against RFC test vectors; `test_interop_vectors.py` (7 tests) parses real signature/KEM containers with an independent parser and verifies through the second implementation. The Ed25519 verifier uses non-constant-time Python big-int arithmetic and is test-only. **PQC leg closed (remaining-work):** `tests/conformance/go_interop/main.go` uses Go's standard-library `crypto/mlkem`/`crypto/mldsa` (independent of pyca) to emit frozen vectors for ML-KEM-768/1024 and ML-DSA-65/87 (`interop_vectors.json`); `test_pqc_interop_vectors.py` (11 tests) parses them through the QuantX adapters and checks sizes (ML-KEM-768 PK 1184 B/CT 1088 B; ML-KEM-1024 PK/CT 1568 B; ML-DSA-65 PK 1952 B/sig 3309 B; ML-DSA-87 PK 2592 B/sig 4627 B). Public keys are deterministic from fixed seeds; ciphertexts and signatures are randomized by design, so those bytes differ on regeneration — verification/decapsulation is the check, not byte equality.

- **Factory (S-013, Steps 8 + remaining-work):** `factory/FACTORY_SPECS.md` specifies the private factory at file level (slicer closure/leak-check, generator wiring/schema/SBOM, reproducible release build, manifest with review-status discipline per P7). **Slicer/generator implemented (remaining-work):** `factory/slicer/` (dependency closure, leak-check, manifest), `factory/generator/` (wiring with option pruning and shared-reference scrubbing, narrowed schema, SBOM), `factory/release/` (reproducible build, rebuild helper). Hygiene order matters: prune `__init__` exports before dropping excluded files; narrow option vocabularies in generated configs. Recipe A slice: 89 source files, zero leaks, byte-identical rebuild, imports and runs ML-DSA-65 under uv. `tests/factory_slicer/test_factory_slicer.py` (8 tests) pins closure/leak/manifest/rebuild behavior. Every slice remains `unreviewed` pending independent review (P7). Builder v2 reconciled to the real validator: custody options include `aws_kms`/`gcp_kms` (D-008) with required `key_id_ref` (E5); `aws_kms`+PQC is now gated warning W12 (backend implemented, real-account proof pending), warning on `gcp_kms`+ML-KEM (W11); the stale `custody.pqc_key_storage: wrapped_seed` export removed. Builder v1 marked superseded. `tests/conformance/test_factory_builder_consistency.py` (7 tests) pins builder↔validator custody parity.

- **Vendor verification + AWS KMS PQC backend (S-016, Steps 9 + remaining-work):** `docs/VENDOR_VERIFICATION.md` records vendor-documentation evidence gathered 2026-12-25 (no vendor accounts or hardware used). AWS KMS documents ML-DSA key specs `ML_DSA_44/65/87` (`ML_DSA_SHAKE_256`, FIPS 140-3 L3 HSMs, RAW ≤4 KB / EXTERNAL_MU) and ML-KEM specs `ML_KEM_512/768/1024` (`ENCAPSULATE_DECAPSULATE`; not in China Regions) — contradicting D-008's original "no ML-KEM key type" row. Google Cloud KMS documents ML-DSA-65 + SLH-DSA signatures and ML-KEM-768/1024 + X-Wing KEMs, both under Preview ("as is") banners. PKCS#11 v3.2 defines `CKM_ML_DSA`/ML-KEM mechanisms; module support varies (Thales Luna HSM 7, wolfPKCS11 documented; no PQC module tested here). Azure Key Vault/Managed HSM still document no PQC key types; Vault remains secret-references-only. D-008's table is corrected accordingly. **Backend implemented (remaining-work):** `AwsKmsBackend` now generates ML-DSA-65/87 keys (`KeySpec=ML_DSA_65/87`, `KeyUsage=SIGN_VERIFY`) and signs with `ML_DSA_SHAKE_256`; generates ML-KEM-768/1024 keys (`KeySpec=ML_KEM_768/1024`, `KeyUsage=ENCAPSULATE_DECAPSULATE`) with encapsulate/decapsulate through a per-instance registry mapping logical key IDs to normalized algorithm + ARN; unknown/unregistered keys fail closed. Fake-client tests prove the API request shape only — they are **not** live AWS proof. `scripts/aws_kms_pqc_smoke.py` requires `QUANTX_AWS_SMOKE=1` and real credentials; it has not been run. Validator E8 became gated warning W12 ("real-account proof pending"); W11 (GCP ML-KEM Preview) unchanged. `tests/conformance/test_vendor_verification.py` (7 tests) pins the evidence and attribution. `.github/workflows/ci.yml` triggers were broadened (`push` to all branches, `pull_request` to any base): stacked PRs previously ran **no CI at all**.

- **Hybrid TLS capability, startup gate, and terminator (S-017, Steps 10 + remaining-work):** `docs/TLS_ENFORCEMENT.md` records measured stack facts (2026-12-25): stdlib `ssl` is OpenSSL 3.0.13 with **no** group-restriction or negotiated-group-readback API; uvicorn populates no `tls_group` ASGI scope key. `quantx_service/tls_capability.py` (attribute-based probe) gates `cmd_run`: `tls_enforcement: required` on an incapable stack exits 3 with a D-016 terminator message before any server starts. **Terminator implemented and live-proven (remaining-work):** `service/terminator/main.go` is a Go TLS 1.3 reverse proxy whose `CurvePreferences` is restricted to the single hybrid group `X25519MLKEM768` (IANA 0x11EC); it forwards the negotiated group as `X-QuantX-TLS-Group`. The ASGI middleware trusts that header **only** from a loopback peer when terminator mode is enabled, and the CLI forces a loopback uvicorn bind in terminator mode (`tls_terminator` config or `QUANTX_TLS_TERMINATOR=1`). Live test in this environment: hybrid client succeeded with group readback `X25519MLKEM768`; classical client handshake failed. `service/tests/test_tls_enforcement_s017.py` (17 tests) pins probe/middleware/startup-refusal behavior; `service/tests/test_tls_terminator_s017.py` (8 tests) pins header-trust rules and persists the live handshake test (skips without Go/openssl). No SR-13 enforcement claim is made for plain-stack (non-terminator) deployments.

## Still open (unchanged — do not weaken)

| Item | Reference | Owner needed |
|---|---|---|
| Real-account AWS KMS PQC smoke proof (`scripts/aws_kms_pqc_smoke.py`, opt-in; backend + fake tests done, no credentials used here); GCP Preview re-check; PQC PKCS#11 module test on real hardware | S-016 | Vendor accounts / hardware |
| Independent security review + ADR sign-offs for all gated components | `docs/adr/` | Independent reviewer (author cannot self-sign, P7) |
| Licence, NDA, escrow, export-control, trademark | S-014 | Lawyer |

S-002 (Go-stdlib FIPS 203/204 interop), S-013 (factory slicer/generator),
S-016 implementation, and S-017 (TLS terminator + live handshake proof) are
closed as engineering work; see `docs/REVIEW_PACKAGE.md` for the independent
review hand-off and `docs/LEGAL_REVIEW_PACKAGE.md` for the legal hand-off.

## Claim discipline

Per P6/P7: passing tests and clean static checks are evidence of
implementation, not of audit or production-readiness. No component in this
repository may be described as "production-ready", "audited", or "reviewed"
until its ADR sign-off exists. The `*.py.md` specification files remain in
the tree as the historical build specifications; the corresponding `.py`
files are the implementation. Where they disagree, `BUILD_INSTRUCTIONS.md`
§2 precedence applies and the disagreement must be recorded here.
