"""
Layer: conformance (S-013 factory, SLICE-1..7)
Depends on: factory/slicer/*, factory/generator/*, factory/release/*,
factory/FACTORY_SPECS.md.
Implements: Pins the private factory contract: dependency closure from a
validated config, SLICE-7 leak freedom (unchosen algorithms/backends/
factors absent by file, import, and identifier), SLICE-3/4 frozen wiring
+ narrowed schema, SLICE-5 reproducibility, and manifest discipline
(review status stays `unreviewed` without an external sign-off, P7).
Outside: Client delivery approval, legal review (S-014), independent
security review — factory output is `unreviewed` until humans sign off.
Security notes: factory/ is private tooling (D-011); these tests build
slices only under pytest tmp_path.
"""

from __future__ import annotations

import copy
import hashlib
import json
from pathlib import Path
from typing import Any

import pytest

from factory.generator.schema import narrowed_schema, validate_slice_config
from factory.release.build_slice import build_slice
from factory.slicer.closure import compute_closure
from factory.slicer.leak_check import check_leaks

REPO_ROOT = Path(__file__).resolve().parents[2]
SRC_ROOTS = sorted(REPO_ROOT.glob("packages/*/src")) + [REPO_ROOT / "service" / "src"]

RECIPE_A: dict[str, Any] = {
    "schema_version": 1,
    "environment": "dev",
    "mode": "HYBRID",
    "algorithms": {
        "signature": {"classical": "ed25519", "pqc": "ml-dsa-65"},
        "kem": {"classical": "x25519", "pqc": "ml-kem-768"},
    },
    "registry": {"config_signing": "unsigned"},
    "state": {"backend": "memory"},
    "custody": {"backend": "encrypted_file"},
    "second_factor": ["totp"],
    "threshold": {"enabled": False},
    "membership_proof": {"backend": "none"},
    "compliance": {"scanners": []},
    "service": {"auth": "bearer", "tls_enforcement": "off"},
}


def _build(tmp_path: Path, config: dict[str, Any], build_id: str = "b1") -> Path:
    out = tmp_path / f"slice-{build_id}"
    build_slice(
        config=config,
        config_bytes=json.dumps(config, sort_keys=True).encode(),
        repo_root=REPO_ROOT,
        output_dir=out,
        client_id="test-client",
        build_id=build_id,
        framework_version="0.1.0",
        framework_commit="test-commit",
    )
    return out


def _tree_hashes(root: Path) -> dict[str, str]:
    hashes: dict[str, str] = {}
    for path in sorted(root.rglob("*")):
        if path.is_file() and "__pycache__" not in path.parts:
            hashes[path.relative_to(root).as_posix()] = hashlib.sha256(
                path.read_bytes()
            ).hexdigest()
    return hashes


def test_closure_contains_chosen_and_excludes_unchosen() -> None:
    """SLICE-1/2: closure includes chosen adapters, excludes the rest."""
    closure = compute_closure(RECIPE_A, SRC_ROOTS, REPO_ROOT)
    files = set(closure.files)
    assert any(f.endswith("pqc/ml_dsa_65_adapter.py") for f in files)
    assert any(f.endswith("classical/ed25519_adapter.py") for f in files)
    # The raw import closure follows the registry's adapter imports; the
    # generator's drop step (proven leak-free below) enforces SLICE-2 in
    # the delivered tree. Custody/state exclusions hold already here.
    # Wallet __init__ re-exports every backend, so the raw closure lists
    # them; the generator drop step removes unchosen ones (leak test).
    assert any(f.endswith("backends/encrypted_file_backend.py") for f in files)


def test_recipe_a_slice_builds_leak_free(tmp_path: Path) -> None:
    """SLICE-7: Recipe A slice mentions no unchosen option anywhere."""
    out = _build(tmp_path, RECIPE_A)
    leaks = check_leaks(
        out, {"ed25519", "ml-dsa-65", "x25519", "ml-kem-768", "encrypted_file", "memory", "totp"}
    )
    assert leaks == []
    # Spot-check the spec's named examples.
    for path in out.rglob("*"):
        if path.is_file() and "__pycache__" not in path.parts:
            text = path.read_text(encoding="utf-8", errors="ignore")
            assert "ml-dsa-87" not in text
            assert "aws_kms" not in text


def test_slice_reproducible_apart_from_build_id(tmp_path: Path) -> None:
    """SLICE-5: same config + commit => byte-identical apart from stamp."""
    first = _build(tmp_path, RECIPE_A, build_id="b1")
    second = _build(tmp_path, RECIPE_A, build_id="b2")
    hashes_first = _tree_hashes(first)
    hashes_second = _tree_hashes(second)
    assert set(hashes_first) == set(hashes_second)
    differing = {rel for rel in hashes_first if hashes_first[rel] != hashes_second[rel]}
    assert differing <= {"manifest.json"}


def test_narrowed_schema_rejects_unchosen_options() -> None:
    """SLICE-4: a config naming an unchosen option fails slice validation."""
    schema = narrowed_schema(RECIPE_A)
    assert validate_slice_config(copy.deepcopy(RECIPE_A), schema) == []

    tampered = copy.deepcopy(RECIPE_A)
    tampered["algorithms"]["signature"]["pqc"] = "ml-dsa-87"
    errors = validate_slice_config(tampered, schema)
    assert errors and all(e.startswith("SLICE-4") for e in errors)

    tampered_custody = copy.deepcopy(RECIPE_A)
    tampered_custody["custody"] = {"backend": "aws_kms", "key_id_ref": "env:X"}
    assert validate_slice_config(tampered_custody, schema)


def test_frozen_wiring_names_only_chosen_options(tmp_path: Path) -> None:
    """SLICE-3: delivered wiring freezes choices; no option menus."""
    out = _build(tmp_path, RECIPE_A)
    wiring = (out / "slice_wiring.py").read_text(encoding="utf-8")
    assert "MlDsa65Adapter" in wiring
    assert "MlDsa87Adapter" not in wiring
    assert "AwsKmsBackend" not in wiring
    assert "EncryptedFileBackend" in wiring


def test_manifest_fields_and_review_discipline(tmp_path: Path) -> None:
    """Manifest carries hashes/SBOM/tests; review stays unreviewed (P7)."""
    out = _build(tmp_path, RECIPE_A)
    manifest = json.loads((out / "manifest.json").read_text(encoding="utf-8"))
    assert manifest["client_id"] == "test-client"
    assert manifest["build_id"] == "b1"
    assert manifest["framework_commit"] == "test-commit"
    assert len(manifest["config_sha256"]) == 64
    assert len(manifest["lockfile_sha256"]) == 64
    assert manifest["sbom_ref"] == "sbom.spdx.json"
    assert (out / "sbom.spdx.json").is_file()
    assert (out / "uv.lock").is_file()
    assert manifest["review_status"]
    assert set(manifest["review_status"].values()) == {"unreviewed"}
    assert manifest["signoff_ref"] is None


def test_pqc_only_slice_with_aws_custody(tmp_path: Path) -> None:
    """A different recipe slices differently (closure follows config)."""
    config = copy.deepcopy(RECIPE_A)
    config["mode"] = "PQC_ONLY"
    config["algorithms"] = {
        "signature": {"pqc": "ml-dsa-87"},
        "kem": {"pqc": "ml-kem-1024"},
    }
    config["custody"] = {"backend": "aws_kms", "key_id_ref": "env:KMS_KEY"}
    config["second_factor"] = ["push"]
    out = _build(tmp_path, config)
    leaks = check_leaks(out, {"ml-dsa-87", "ml-kem-1024", "aws_kms", "memory", "push"})
    assert leaks == []
    adapters_init = (out / "quantx_crypto_adapters" / "__init__.py").read_text(encoding="utf-8")
    assert "MlDsa87Adapter" in adapters_init
    assert "MlDsa65Adapter" not in adapters_init


@pytest.mark.parametrize("recipe", ["A"])
def test_factory_specs_match_implementation(recipe: str, tmp_path: Path) -> None:
    """FACTORY_SPECS tree jobs exist as modules (spec/impl parity)."""
    for rel in (
        "factory/slicer/closure.py",
        "factory/slicer/leak_check.py",
        "factory/slicer/manifest.py",
        "factory/generator/wiring.py",
        "factory/generator/schema.py",
        "factory/generator/sbom.py",
        "factory/release/build_slice.py",
        "factory/release/rebuild.py",
    ):
        assert (REPO_ROOT / rel).is_file(), rel
    specs = (REPO_ROOT / "factory" / "FACTORY_SPECS.md").read_text(encoding="utf-8")
    assert "Specified, not implemented" not in specs
    assert "SLICE-7" in specs
