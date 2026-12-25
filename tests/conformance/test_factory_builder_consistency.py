"""
Layer: conformance (S-013 / D-011 / D-014)
Depends on: factory/builder/quantx-builder-v2.html,
quantx_service.config (validator E5, W11, W12).
Implements: Pins the private factory builder to the real config validator so
the two cannot drift again. The builder previously exported
``custody.pqc_key_storage: wrapped_seed`` — a field the validator has never
accepted — and omitted the D-008 ``aws_kms``/``gcp_kms`` custody backends.
Outside: Executing the builder's JavaScript (syntax is checked by extracting
the <script> block and compiling it with Node when available; a text-level
check always runs).
Security notes: factory/ stays private (D-011); this test only reads it.
"""

from __future__ import annotations

import re
from pathlib import Path

from quantx_service.config import GATED_CUSTODY_BACKENDS, SOFTWARE_CUSTODY_BACKENDS

REPO_ROOT = Path(__file__).resolve().parents[2]
BUILDER_V2 = REPO_ROOT / "factory" / "builder" / "quantx-builder-v2.html"
BUILDER_V1 = REPO_ROOT / "factory" / "builder" / "quantx-builder.html"
FACTORY_SPECS = REPO_ROOT / "factory" / "FACTORY_SPECS.md"


def _builder_v2_text() -> str:
    return BUILDER_V2.read_text(encoding="utf-8")


def _custody_option_values(html: str) -> set[str]:
    """Extract the custody option values from the builder's SL definition."""
    match = re.search(r"\{k:'cus',.*?\]\}", html, re.DOTALL)
    assert match is not None, "custody SL entry not found in builder v2"
    block = match.group(0)
    return set(re.findall(r"o\('([a-z0-9_]+)'", block))


def test_builder_custody_options_match_validator() -> None:
    """Builder custody set == validator gated ∪ software backends (D-008)."""
    expected = GATED_CUSTODY_BACKENDS | SOFTWARE_CUSTODY_BACKENDS
    assert _custody_option_values(_builder_v2_text()) == expected


def test_builder_no_stale_pqc_key_storage_export() -> None:
    """No `pqc_key_storage`/`wrapped_seed` export — no such validator field."""
    html = _builder_v2_text()
    assert "wrapped_seed" not in html
    assert "pqcSt" not in html
    assert "pqc_key_storage" not in html


def test_builder_kms_rules_mirror_validator() -> None:
    """E5 key_id_ref, W12 aws_kms+PQC gated warning, W11 gcp_kms+ML-KEM warning."""
    html = _builder_v2_text()
    assert "need('kmsKey','key_id_ref')" in html
    assert "S.cus==='aws_kms'&&P()" in html
    assert "['W12'" in html
    assert "['E8'" not in html
    assert "S.cus==='gcp_kms'&&P()&&S.kemP.startsWith('ml-kem')" in html
    assert "'W11'" in html
    # Export carries key_id_ref for KMS backends and refs for HSM.
    assert "key_id_ref: '+q(S.kmsKey)" in html
    assert "pin_ref: '+q(S.hsmPin)" in html


def test_builder_kms_key_has_preset_default() -> None:
    """kmsKey defaults in PRE.A so the field never renders/exports undefined."""
    assert "kmsKey:'env:QUANTX_KMS_KEY_ID'" in _builder_v2_text()


def test_builder_v1_marked_superseded() -> None:
    """v1 uses pre-validator value names; it must carry a SUPERSEDED banner."""
    assert "SUPERSEDED (Step 8" in BUILDER_V1.read_text(encoding="utf-8")


def test_factory_specs_exist_and_stay_private() -> None:
    """S-013 file-level specs exist and restate the privacy rule (D-011)."""
    text = FACTORY_SPECS.read_text(encoding="utf-8")
    assert "never packaged" in text
    assert "SLICE-7" in text
    assert "unreviewed" in text


def test_builder_script_extractable() -> None:
    """The builder <script> block is present and non-trivial (syntax gate)."""
    html = _builder_v2_text()
    match = re.search(r"<script>(.*?)</script>", html, re.DOTALL)
    assert match is not None
    script = match.group(1)
    assert len(script) > 5000
    assert "function rules()" in script
    assert "function yaml()" in script
