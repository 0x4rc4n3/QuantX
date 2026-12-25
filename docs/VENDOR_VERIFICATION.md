# Vendor-Claim Verification (S-016)

**Question.** Do the vendor capability statements behind D-008 — AWS KMS,
Google Cloud KMS, PKCS#11 HSM modules, Azure Key Vault/Managed HSM, and
HashiCorp Vault — still hold against each vendor's own documentation?

**Verdict.** The D-008 table is partly stale. Vendor documentation now
confirms PQC key types at both AWS KMS and Google Cloud KMS that the table
denies or understates, while QuantX's own backends and validator still
refuse them. That refusal stays in force: it is fail-closed and correct for
the code as shipped. What changes here is the evidence record and the
D-008 capability table — not runtime behavior. No vendor account was used;
every statement below is vendor-documentation evidence, not tested
account/hardware proof, and `aws_kms`/`gcp_kms` remain `gated` (D-014)
until real-account smoke tests exist.

## AWS KMS — ML-DSA and ML-KEM key types exist

AWS documentation states that AWS KMS supports ML-DSA keys for
post-quantum digital signatures and ML-KEM keys for post-quantum key
establishment, following FIPS 204 and FIPS 203 respectively [1]. The
ML-DSA key specs are `ML_DSA_44`, `ML_DSA_65`, and `ML_DSA_87`, all using
the `ML_DSA_SHAKE_256` signing algorithm, with keys created and protected
in FIPS 140-3 Security Level 3 validated HSMs; messages up to 4 KB sign
directly with the `RAW` message type, and larger messages use externally
computed μ with the `EXTERNAL_MU` message type [1] [2]. The ML-KEM key
specs are `ML_KEM_512`, `ML_KEM_768`, and `ML_KEM_1024` under the
`ENCAPSULATE_DECAPSULATE` key usage, with `Encapsulate` and `Decapsulate`
operations and public-key download for external encapsulation [1] [2].
ML-KEM keys are not available in the China Regions [1].

This contradicts two D-008 statements: the table row "no ML-KEM key type"
for `aws_kms` is no longer true at the vendor, and the validator comment
"AWS KMS does not support ML-DSA or ML-KEM algorithms" describes the
vendor incorrectly. It does **not** follow that QuantX should accept
`aws_kms` with PQC algorithms today. The shipped `AwsKmsBackend` hardcodes
`RSASSA_PSS_SHA_256` in its resident signer, creates no ML-DSA or ML-KEM
keys, and raises `BackendUnavailableError` for ML-KEM generation and
decapsulation. Relaxing validator rule E8 before the backend implements
`ML_DSA_*` signing and `ML_KEM_*` encapsulate/decapsulate would produce
configs that validate and then fail at runtime — the opposite of
fail-closed. E8 therefore stays, with its rationale corrected: the
limitation is QuantX's backend, not the vendor.

## Google Cloud KMS — ML-DSA-65 and ML-KEM are Preview

Google's Cloud KMS documentation lists a PQC digital-signature offering
under an explicit **Preview** banner: pure randomized `ML-DSA-65` and
`SLH-DSA-SHA2-128s`, plus `HASH-SLH-DSA-SHA2-128s-SHA256`, with standalone
variants only because no hybridization standard is supported [3]. The
algorithms reference lists the `KEY_ENCAPSULATION` key purpose with
`ML_KEM_768`, `ML_KEM_1024`, and the hybrid X-Wing KEM (`KEM_XWING`,
combining ML-KEM-768 with X25519) as quantum-safe [4], and the KEM guide
carries the same **Preview** banner [5]. Two consequences follow. First,
D-008's "ML-DSA, SLH-DSA, per Google" is directionally right but must be
qualified as Preview, ML-DSA-65 only. Second, the shipped
`GcpKmsBackend.decapsulator_for` already returns a decapsulator, and
validator warning W11 ("preview only") remains the correct posture:
Preview features are "as is" under Google's Pre-GA terms [3] [5], so no
production claim may rest on them.

## PKCS#11 — mechanisms standardized; module support varies

The PKCS#11 v3.2 specification introduces ML-DSA and ML-KEM key types and
mechanisms, including `CKM_ML_DSA` [6] [7]. Vendor and open-source modules
already advertise support — Thales documents an ML-DSA programming guide
for Luna HSM 7 with `CKM_ML_DSA` mechanisms [8], and wolfPKCS11 documents
ML-KEM and ML-DSA support including seed-based private-key import [9] —
while IBM's documentation describes the v3.2 additions for its adapters
[7]. D-008's conditional phrasing ("yes, if the module advertises it") is
therefore the right shape and stays. What does **not** exist in this
repository is a tested PQC PKCS#11 module: `HsmPkcs11Backend` is exercised
against fakes, SoftHSM2 has no PQC mechanisms, and no real HSM was
available for this verification. The `hsm_pkcs11` row remains a capability
*condition to probe at runtime*, never a blanket claim.

## Azure Key Vault / Managed HSM — still no PQC key types

D-008 states Azure is not offered because no PQC key types existed as of
August 2026. That remains correct. Current Microsoft documentation and
support answers list RSA, EC, and AES key types for Key Vault and Managed
HSM with no ML-KEM or ML-DSA key types [10] [11]; third-party summaries
agree that SymCrypt gained ML-KEM/ML-DSA library support while Key Vault
and Managed HSM do not expose native PQC key types [12]. The exclusion
stands until Microsoft documents otherwise.

## HashiCorp Vault — secret references only, unchanged

D-008 point 7 restricts Vault to secret-reference resolution
(`vault:path` in `_ref` fields) and states Vault PQC key support was not
verified. Nothing in this pass found vendor documentation contradicting
that restriction, and no Vault PQC custody claim is made. The restriction
stands; the runtime still refuses `vault:` resolution
(`resolve_secret_ref` raises), which is fail-closed and consistent.

## What this changes, and what it does not

D-008's capability table is corrected: `aws_kms` gains ML-DSA signing and
ML-KEM decapsulation as *vendor-documented* capabilities that QuantX does
not yet implement; `gcp_kms` ML-DSA is qualified to ML-DSA-65 Preview and
ML-KEM to Preview. Validator E8 and backend ML-KEM refusals stay, with
comments corrected to attribute the limitation to QuantX's backend. The
builder's custody descriptions are updated to match. Remaining S-016 work
is implementation plus proof: `ML_DSA_SHAKE_256` signing and
`ML_KEM_*` encapsulate/decapsulate in `AwsKmsBackend`, a real-account
smoke test per vendor, a PQC-capable PKCS#11 module test, and only then
reconsidering E8. Until that lands, every KMS/HSM option stays `gated`
and no production claim is made (P6/P7, D-014).

## References

[1]: https://docs.aws.amazon.com/kms/latest/developerguide/pqkeys.html "Post-quantum keys in AWS KMS - AWS Key Management Service"
[2]: https://docs.aws.amazon.com/kms/latest/developerguide/symm-asymm-choose-key-spec.html "Key spec reference - AWS Key Management Service"
[3]: https://cloud.google.com/kms/docs/digital-signatures "Digital signatures - Cloud Key Management Service"
[4]: https://cloud.google.com/kms/docs/algorithms "Key purposes and algorithms - Cloud Key Management Service"
[5]: https://cloud.google.com/kms/docs/key-encapsulation-mechanisms "Key encapsulation mechanisms - Cloud Key Management Service"
[6]: https://docs.oasis-open.org/pkcs11/pkcs11-spec/v3.2/pkcs11-spec-v3.2.html "PKCS #11 Specification Version 3.2 - OASIS Open"
[7]: https://www.ibm.com/docs/en/linux-on-systems?topic=information-pkcs-11-30-32-features "Supported features of PKCS #11 3.0 through 3.2 - IBM"
[8]: https://thalesdocs.com/gphsm/luna/7/docs/network/Content/sdk/extensions/pqc/ML-DSA_programming_guide.htm "ML-DSA Programming Guide for Luna HSM - Thales Docs"
[9]: https://www.wolfssl.com/post-quantum-cryptography-in-pkcs11-ml-kem-and-ml-dsa-in-wolfssl-and-wolfpkcs11/ "Post-Quantum Cryptography in PKCS#11: ML-KEM and ML-DSA - wolfSSL"
[10]: https://learn.microsoft.com/en-us/answers/questions/6093358/post-quantum-encryption "Post-quantum encryption - Microsoft Q&A"
[11]: https://learn.microsoft.com/en-us/answers/questions/6090171/post-quantum-options-and-backup-recovery-in-azure "Post-quantum options and backup recovery in Azure Key Vault - Microsoft Q&A"
[12]: https://www.encryptionconsulting.com/education-center/commercial-key-management-solution-features/ "Key Management Solution Features - Encryption Consulting"
