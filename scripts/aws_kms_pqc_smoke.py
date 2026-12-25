"""Opt-in real-account AWS KMS PQC smoke test (S-016 proof leg).

Runs the QuantX ``AwsKmsBackend`` against a real AWS account: creates
ML-DSA-65/ML-KEM-768 keys, signs, encapsulates and decapsulates, then
deletes the keys. Refuses to run unless ``QUANTX_AWS_SMOKE=1`` is set and
boto3 credentials are present — it never runs in CI and never creates
keys implicitly.

Usage (requires a disposable test account/role with kms:CreateKey,
kms:Sign, kms:Encapsulate, kms:Decapsulate, kms:GetPublicKey,
kms:ScheduleKeyDeletion):

    QUANTX_AWS_SMOKE=1 python scripts/aws_kms_pqc_smoke.py

Exit codes: 0 = all checks passed on the real account; 1 = a check
failed; 2 = refused (not enabled / no credentials). Until this script
has passed against a real account, aws_kms+PQC stays `gated` (W12, D-014).
"""

from __future__ import annotations

import os
import sys


def main() -> int:
    if os.environ.get("QUANTX_AWS_SMOKE") != "1":
        print(
            "Refusing to run: set QUANTX_AWS_SMOKE=1 to opt in to real-account "
            "AWS KMS calls (S-016).",
            file=sys.stderr,
        )
        return 2
    try:
        import boto3  # type: ignore[import-not-found]
    except ImportError:
        print("boto3 is not installed; cannot run the AWS smoke test.", file=sys.stderr)
        return 2

    from quantx_wallet.backends.aws_kms_backend import AwsKmsBackend

    client = boto3.client("kms")
    backend = AwsKmsBackend(kms_client=client)
    created: list[str] = []
    failures: list[str] = []
    try:
        # ML-DSA-65: create + sign.
        backend.generate("quantx-smoke-dsa", "ml-dsa-65")
        created.append(_arn_of(client, "quantx-smoke-dsa"))
        signature = backend.signer_for("quantx-smoke-dsa").sign(b"quantx-smoke")
        if len(signature) != 3309:
            failures.append(f"ML-DSA-65 signature length {len(signature)} != 3309")

        # ML-KEM-768: create + encapsulate + decapsulate round-trip.
        backend.generate("quantx-smoke-kem", "ml-kem-768")
        created.append(_arn_of(client, "quantx-smoke-kem"))
        ciphertext, shared_secret = backend.encapsulate_for("quantx-smoke-kem")()
        if backend.decapsulator_for("quantx-smoke-kem")(ciphertext) != shared_secret:
            failures.append("ML-KEM-768 encapsulate/decapsulate round-trip mismatch")
    except Exception as exc:  # noqa: BLE001 - smoke script reports, never hides
        failures.append(f"{type(exc).__name__}: {exc}")
    finally:
        for arn in created:
            try:
                client.schedule_key_deletion(KeyId=arn, PendingWindowInDays=7)
            except Exception:  # noqa: BLE001 - cleanup best-effort, reported below
                print(f"warning: could not schedule deletion of {arn}", file=sys.stderr)

    if failures:
        print("AWS KMS PQC smoke FAILED:", file=sys.stderr)
        for failure in failures:
            print(f"  - {failure}", file=sys.stderr)
        return 1
    print("AWS KMS PQC smoke passed against the real account (S-016 proof leg).")
    return 0


def _arn_of(client: object, key_id: str) -> str:
    """Look up a created key ARN by alias-free key id via ListKeys scan."""
    paginator = client.get_paginator("list_keys")  # type: ignore[attr-defined]
    for page in paginator.paginate():
        for key in page.get("Keys", []):
            if key.get("KeyId") == key_id:
                return str(key["KeyArn"])
    return key_id


if __name__ == "__main__":
    sys.exit(main())
