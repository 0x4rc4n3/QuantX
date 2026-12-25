# Legal Review Package (S-014)

**Status: OUTSTANDING — requires qualified legal counsel.** Nothing in
this package is legal advice and no licence grant is made by implication.
The repository currently contains **no licence file**; until counsel
advises otherwise, treat the code as all-rights-reserved and do not
redistribute.

## Decisions counsel is asked to make

1. **Licence choice.** Pick and record: source-available vs. open-source
   (which licence), patent grant scope, and whether the private factory
   (`factory/`, D-011) is carved out under different terms.
2. **NDA / delivery terms.** Client slices are built by the private
   factory; counsel to draft the NDA and delivery/escrow terms referenced
   by `docs/16-delivery-and-factory.md`.
3. **Source escrow.** Whether to escrow the private factory + framework
   source, with what release triggers.
4. **Export control.** Post-quantum cryptography is export-controlled in
   several jurisdictions (e.g. mass-market/self-classification filings,
   ECCN considerations). Counsel to classify and document permitted
   distribution channels.
5. **Trademark.** "QuantX" name/logo registration and usage policy.
6. **Vendor terms.** AWS/GCP/HSM Preview-feature terms (notably GCP
   "as is" Preview) and their effect on client commitments (W11/W12).
7. **Claims discipline.** Marketing review against P6/P7: no
   "audited/production-ready" claims until independent review exists
   (`docs/REVIEW_PACKAGE.md`).

## Inputs counsel will need

- `docs/16-delivery-and-factory.md` (delivery model, checklist).
- `docs/DECISIONS.md` (D-011 factory privacy, D-014 gating).
- `docs/VENDOR_VERIFICATION.md` (vendor capability/Preview status).
- `factory/FACTORY_SPECS.md` (what a slice contains, manifest terms).

## Record of decision

Counsel's determinations should be recorded here (date, advisor, licence
chosen, escrow/N DA/export/trademark dispositions) before any public
release or client delivery. Until then: **no licence, no delivery, no
production claim.**
