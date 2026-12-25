"""
Layer: conformance (S-016 / D-008 / D-014)
Depends on: docs/VENDOR_VERIFICATION.md, docs/DECISIONS.md (D-008),
quantx_service.config (E8), quantx_wallet AWS backend, builder v2.
Implements: Pins the 2026-12-25 vendor-documentation findings and the
posture they produced. Vendor docs confirm AWS KMS ML-DSA / ML-KEM key
types and GCP Cloud KMS ML-DSA-65 / ML-KEM Preview offerings. The AWS
backend now implements ML_DSA_SHAKE_256 signing and ML-KEM
encapsulate/decapsulate (S-016 implementation leg), so validator E8 is
retired to gated warning W12; real-account proof is still pending and
the option stays `gated` (D-014).
Outside: Real vendor accounts/HSMs (none available; mocks prove API shape
only, per D-014). Executing vendor APIs.
Security notes: This test must fail if anyone reintroduces the false
"AWS has no ML-KEM" vendor claim, drops the W12 gated warning, or
upgrades `gated` options without the evidence this file demands.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest
from quantx_core.exceptions.backend_unavailable_error import BackendUnavailableError
from quantx_service.config import validate_config
from quantx_wallet.backends.aws_kms_backend import AwsKmsBackend

REPO_ROOT = Path(__file__).resolve().parents[2]
VENDOR_DOC = REPO_ROOT / "docs" / "VENDOR_VERIFICATION.md"
DECISIONS = REPO_ROOT / "docs" / "DECISIONS.md"
BUILDER_V2 = REPO_ROOT / "factory" / "builder" / "quantx-builder-v2.html"


def _aws_pqc_config() -> dict[str, Any]:
    return {
        "schema_version": 1,
        "environment": "dev",
        "mode": "HYBRID",
        "algorithms": {
            "signature": {"classical": "ed25519", "pqc": "ml-dsa-65"},
            "kem": {"classical": "x25519", "pqc": "ml-kem-768"},
        },
        "registry": {"config_signing": "unsigned"},
        "state": {"backend": "memory"},
        "custody": {"backend": "aws_kms", "key_id_ref": "env:QUANTX_KMS_KEY_ID"},
        "second_factor": ["totp"],
        "threshold": {"enabled": False},
        "membership_proof": {"backend": "none"},
        "compliance": {"scanners": []},
        "service": {"auth": "bearer", "tls_enforcement": "off"},
    }


def test_vendor_verification_doc_records_findings() -> None:
    """S-016 evidence exists, cites vendor docs, claims no account proof."""
    text = VENDOR_DOC.read_text(encoding="utf-8")
    for needle in (
        "ML_DSA_44",
        "ML_KEM_768",
        "ML-DSA-65",
        "KEY_ENCAPSULATION",
        "CKM_ML_DSA",
        "Preview",
        "No vendor account was used",
        "remain `gated`",
    ):
        assert needle in text, f"missing S-016 evidence marker: {needle}"
    # Every reference must be a vendor/OASIS primary source URL.
    for url in (
        "docs.aws.amazon.com/kms",
        "cloud.google.com/kms/docs",
        "docs.oasis-open.org/pkcs11",
    ):
        assert url in text, f"missing primary-source URL fragment: {url}"


def test_d008_table_corrected_not_relaxed() -> None:
    """D-008 records vendor-offered AWS PQC as not-yet-implemented."""
    text = DECISIONS.read_text(encoding="utf-8")
    assert "not yet implemented in QuantX" in text
    assert "ML_KEM_512/768/1024" in text
    assert "ML_DSA_44/65/87" in text
    # The false vendor claim must be gone from the D-008 section (the
    # correction note may quote it historically, so scope to the table).
    d008 = text.split("## D-008")[1].split("## D-009")[0]
    table = d008.split("The AWS row is the S-016 correction")[0]
    assert "no ML-KEM key type" not in table.lower()


def test_e8_retired_to_w12_for_aws_kms_with_pqc() -> None:
    """Backend implemented: E8 error gone, gated W12 warning present."""
    errors, warnings = validate_config(_aws_pqc_config())
    assert not any("E8" in e for e in errors)
    assert any("W12" in w and "aws_kms" in w and "gated" in w for w in warnings)


def test_e8_allows_aws_kms_classical_only() -> None:
    """Classical-only aws_kms config: no E8 error and no W12 (no false block)."""
    cfg = _aws_pqc_config()
    cfg["mode"] = "CLASSICAL_ONLY"
    cfg["algorithms"] = {
        "signature": {"classical": "ed25519"},
        "kem": {"classical": "x25519"},
    }
    errors, warnings = validate_config(cfg)
    assert not any("E8" in e for e in errors)
    assert not any("W12" in w for w in warnings)


def test_aws_backend_unavailable_still_fails_closed() -> None:
    """Unavailable backend refuses everything, PQC included (SR-6)."""
    backend = AwsKmsBackend(kms_client=object(), force_unavailable=True)
    with pytest.raises(BackendUnavailableError):
        backend.generate("kem-key-1", "ml-kem-768")
    with pytest.raises(BackendUnavailableError):
        backend.decapsulator_for("kem-key-1")


def test_builder_descriptions_match_s016() -> None:
    """Builder must not repeat the stale 'no ML-DSA/ML-KEM at AWS' claim."""
    html = BUILDER_V2.read_text(encoding="utf-8")
    assert "no ML-DSA/ML-KEM key types" not in html
    assert "Vendor offers ML-DSA/ML-KEM" in html
    assert "vendor Preview" in html
    assert "S-016" in html


def test_ci_triggers_cover_stacked_prs() -> None:
    """CI must gate stacked PRs (any base) and all branch pushes."""
    workflow = (REPO_ROOT / ".github" / "workflows" / "ci.yml").read_text(encoding="utf-8")
    assert 'branches: ["**"]' in workflow
    # pull_request carries no branches:[main] restriction any more.
    pr_block = workflow.split("pull_request:")[1].split("schedule:")[0]
    assert "branches: [main]" not in pr_block
    assert "branches: [main]" not in workflow.split("schedule:")[0]
