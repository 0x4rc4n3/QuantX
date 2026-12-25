# `merkle_and_anonymous_proof.md`

**Location:** `docs/adr/` · **Status:** implemented (2026-12-25) — **UNREVIEWED**. The components below exist and pass their tests (see `docs/IMPLEMENTATION_STATUS.md`), but no independent sign-off has been logged; per P7 they may not be called "production-ready", "audited", or "reviewed" until an outside reviewer signs off here.

## Purpose
The architecture decision record where `MerkleMembershipProof` and `AnonymousProofBackend`'s eventual outside-reviewer sign-off gets logged, per `BUILD_PROMPT.md` §5's `GATE_REVIEW_REQUIRED` notice.

## Required contents / behavior
- **Components covered:** `packages/quantx-zkp/src/quantx_zkp/merkle_membership_proof.py`, `.../anonymous_proof_backend.py`
- **Status: UNREVIEWED (implemented, awaiting independent review).** No sign-off has been logged — none of the components above may be called "production-ready" in any doc, README, or client material until someone *other than the implementing author* has reviewed the eventual implementation and logged that review here.
- **What the reviewer should confirm:** That the membership-proof verifier actually walks the path to the root rather than performing a lookup-table check (SR-2), and that `AnonymousProofBackend` remains unimplemented (`NotImplementedError`) until a funded, scoped external audit happens (D9).
- **Sign-off log:** *(empty — implementation exists and is test-passing as of 2026-12-25; independent review has not happened. An AI coding agent completing the components above is the author for gate-review purposes, and may not sign off on its own work here. To sign off: add reviewer name/affiliation, date, scope reviewed, and evidence pointers below.)*

## Non-negotiable principles that apply
- **P7.** Nothing is called "production-ready", "audited", or "reviewed" until it actually has been, by someone other than the author.

## Source docs
`10-security-requirements.md`, `14-directory-structure.md`
