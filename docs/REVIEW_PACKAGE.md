# Independent Security Review Package (P7)

**Status: OUTSTANDING — no sign-off exists.** QuantX components remain
`gated` (D-014) and no component may be described as reviewed, audited,
or production-ready until an independent reviewer — someone other than
the author — signs the ADR records listed below. This package assembles
everything a reviewer needs; it does not pre-empt their judgement.

## What to review

| ADR | Component | Key risks to examine |
|---|---|---|
| `docs/adr/algorithm_registry.md` | Layer 3 registry | Fail-closed registration, downgrade paths |
| `docs/adr/signature_combiner.md` | Layer 2 signature combiner | Domain separation, partial-signature replay |
| `docs/adr/kem_combiner.md` | Layer 2 KEM combiner + HKDF binding | Transcript binding, implicit rejection |
| `docs/adr/key_wallet_backends.md` | Layer 6–7 wallet/backends | Resident-key non-export, AWS/GCP API mapping |
| `docs/adr/threshold_policy_and_manager.md` | Layer 8 threshold | Duplicate-key rejection, quorum logic |
| `docs/adr/merkle_and_anonymous_proof.md` | Layer 9 ZKP | Merkle soundness; anonymous backend is interface-only (D-003) |

## Evidence index (all reproducible from a clean checkout)

- Golden vectors (S-002): `packages/quantx-combiners/tests/golden_vectors.json`
  + `tests/conformance/test_pqc_interop_vectors.py` (Go stdlib FIPS 203/204
  interop, frozen in `tests/conformance/interop_vectors.json`).
- Conformance/recipes: `tests/conformance/` (Layers 0–1 contracts, Recipes
  A/B/C, wallet/session shapes, vendor-claim pins, factory builder parity).
- Security suite: `tests/security/` (SR-01…SR-15) and per-package
  `tests/security/` suites.
- Vendor evidence: `docs/VENDOR_VERIFICATION.md` (documentation-grade;
  real-account proof still pending for AWS/GCP/HSM — see S-016).
- Factory: `factory/FACTORY_SPECS.md` + `tests/factory_slicer/` (SLICE-1..7;
  slices build `unreviewed` by construction).
- TLS: `docs/TLS_ENFORCEMENT.md`, `service/terminator/` (Go, group-restricted),
  `service/tests/test_tls_terminator_s017.py` (live handshake proof).
- CI gates: ruff, Black, strict mypy, full pytest, Bandit, pip-audit —
  see `.github/workflows/ci.yml` and `docs/IMPLEMENTATION_STATUS.md`.

## Sign-off record (to be completed by the reviewer, not the author)

For each ADR above, record: reviewer name/organisation, date, commit
reviewed, findings (critical/high/medium/low), and disposition. Attach
the record; the factory manifest's `signoff_ref` field is where a slice
references it. Until then every `review_status` stays `unreviewed`.

## Known limitations the reviewer should weigh

1. AWS/GCP/HSM backends are proven against fakes, not real accounts or
   hardware (S-016 proof leg outstanding; opt-in smoke script at
   `scripts/aws_kms_pqc_smoke.py`).
2. GCP PQC offerings are vendor Preview ("as is") — W11.
3. The stdlib-only Ed25519 verifier in `tests/conformance/` is
   test-only and not constant-time.
4. No FIPS 140 validation claim is made for any backend build.
