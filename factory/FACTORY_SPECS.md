# QuantX Factory — File-Level Specifications (S-013)

**Status:** Implemented (S-013). The factory is private tooling
(`docs/16-delivery-and-factory.md`, D-011): `factory/` is never packaged,
published, or included in any client slice. `slicer/`, `generator/`, and
`release/` implement SLICE-1..7 with tests in `tests/factory_slicer/`.
Every slice still builds as `unreviewed` until an independent sign-off
is attached (P7) — implementation is not review.

**Depends on:** validated `quantx.yaml` (`docs/15-config-and-composition.md`),
Layer 0–10 packages, conformance suites (`tests/conformance/`, D-014).

## Tree and file jobs

```
factory/
├── FACTORY_SPECS.md      # this file — the contract
├── slicer/
│   ├── closure.py        # SLICE-1: config -> dependency closure -> file list
│   ├── leak_check.py     # SLICE-7: excluded names/identifiers absent from output
│   └── manifest.py       # build manifest (see below)
├── generator/
│   ├── wiring.py         # SLICE-3: frozen wiring, no option menus
│   ├── schema.py         # SLICE-4: narrowed schema/validator for slice options
│   └── sbom.py           # SBOM + lockfile copy into the delivery
├── builder/
│   ├── quantx-builder-v2.html  # current configurator (reconciled Step 8)
│   ├── quantx-builder.html     # SUPERSEDED v1 — do not extend; kept for history
│   └── quantx-puzzle.html      # visual explainer, not a config source
├── release/
│   ├── build_slice.py    # reproducible build (SLICE-5), build-ID stamp only diff
│   ├── sign_image.py     # sidecar image build + signing (hosted delivery, D-013)
│   └── rebuild.py        # CVE/fix rebuild of affected slices + release notes
└── tests/
    ├── test_slice_leak.py        # SLICE-7 per recipe
    ├── test_reproducibility.py   # SLICE-5 byte-identical apart from build ID
    └── test_manifest.py          # manifest fields + review-status discipline
```

## Rules (from `docs/16`, restated as acceptance criteria)

- **SLICE-1/2.** Input is a *validated* `quantx.yaml` only. Output is the
  minimum file set by static dependency closure from the chosen components.
  Unchosen adapters/backends/options are absent — no file, import, registry
  entry, comment, or doc mention.
- **SLICE-3/4.** Delivered wiring freezes the client's choices; the delivered
  schema accepts only the slice's options. A delivered config naming an
  unchosen option must fail validation.
- **SLICE-5.** Same config + framework version ⇒ byte-identical output apart
  from the build-ID stamp. `test_reproducibility.py` builds Recipe A twice
  and diffs.
- **SLICE-6.** Generated output is never hand-edited; changes go to the
  private repo and rebuild.
- **SLICE-7.** `test_slice_leak.py` asserts excluded file names and
  identifiers (e.g. `ml-dsa-87`, `aws_kms` for a Recipe A slice) appear
  nowhere in the output tree, including comments and docs.
- **Manifest.** Client ID, build ID, framework version + commit, SHA-256 of
  config, lockfile hash, SBOM reference, test results, and per-component
  review status. Review status is `unreviewed` unless a sign-off record from
  someone other than the author is attached (P7). A build is never described
  as reviewed/audited/production-ready without that record.

## Builder reconciliation (Step 8, done)

`quantx-builder-v2.html` previously exported `custody.pqc_key_storage:
wrapped_seed`, which matches **no** field in the real validator
(`service/src/quantx_service/config.py`) and predates D-007/D-008. Fixed:

- Custody options now include `aws_kms` and `gcp_kms` (D-008) alongside
  `memory_raw`, `encrypted_file`, `os_keychain`, `hsm_pkcs11`, each gated.
- `aws_kms`/`gcp_kms` require `key_id_ref` (validator E5); the builder
  enforces it and exports it.
- Selecting `aws_kms` with any PQC algorithm is a builder **error** (E8,
  mirroring the validator); `gcp_kms` with ML-KEM is a **warning** (W11).
- `wrapped_seed` export removed. PQC seed custody is expressed by the
  backend choice itself: software custody stores seeds under D-007
  `key_format` tags (`mldsa65-seed-v1`, …); resident backends (D-008) never
  export seed material. The builder states this instead of inventing a field.
- Recipe B/C presets export validator-clean custody (`hsm_pkcs11` + refs).

`quantx-builder.html` (v1) is superseded: it uses pre-validator value names
(`raw`/`file`/`kc`/`hsm`) and must not be used to generate configs.

## What remains before the factory may build a client slice

1. Implement `slicer/`, `generator/`, `release/` per above with their tests.
2. Independent review sign-offs for gated components (manifest discipline).
3. Vendor verification (S-016) for any slice naming `aws_kms`/`gcp_kms`/
   `hsm_pkcs11` production custody.
4. Legal review of licence/NDA/escrow terms (S-014, `docs/16` checklist).

Until then the factory output status for every slice is `unreviewed`.
