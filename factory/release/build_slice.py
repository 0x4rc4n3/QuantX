"""SLICE-5: reproducible slice build.

Layer: factory (private tooling, D-011)
Depends on: slicer.closure, slicer.leak_check, slicer.manifest,
generator.wiring/schema/sbom.
Implements: ``build_slice`` — copies the closure file set into a fresh
output directory, rewrites package inits to chosen exports only, drops
frozen wiring + narrowed schema + SBOM + manifest, and runs the SLICE-7
leak check. Same config + framework commit => byte-identical output
apart from the build-ID stamp in the manifest.
"""

from __future__ import annotations

import json
import shutil
from pathlib import Path
from typing import Any

from factory.generator.sbom import build_sbom
from factory.generator.schema import narrowed_schema
from factory.generator.wiring import (
    drop_excluded_files,
    excluded_modules,
    generate_wiring,
    narrow_vocabularies,
    prune_inits,
    rewrite_inits,
    scrub_shared_references,
)
from factory.slicer.closure import compute_closure
from factory.slicer.leak_check import ALL_OPTION_VALUES, check_leaks
from factory.slicer.manifest import build_manifest, sha256_hex, write_manifest


def _chosen_options(config: dict[str, Any]) -> set[str]:
    chosen: set[str] = set()
    algorithms = config.get("algorithms", {}) or {}
    for group in ("signature", "kem"):
        for value in (algorithms.get(group, {}) or {}).values():
            if value:
                chosen.add(str(value))
    custody = (config.get("custody", {}) or {}).get("backend")
    if custody:
        chosen.add(str(custody))
    state = (config.get("state", {}) or {}).get("backend")
    if state:
        chosen.add(str(state))
    for factor in config.get("second_factor", []) or []:
        chosen.add(str(factor))
    return chosen


def build_slice(
    *,
    config: dict[str, Any],
    config_bytes: bytes,
    repo_root: Path,
    output_dir: Path,
    client_id: str,
    build_id: str,
    framework_version: str,
    framework_commit: str,
    test_results: dict[str, str] | None = None,
    signoff_ref: str | None = None,
) -> dict[str, Any]:
    """Build one slice; raises ValueError if the leak check fails."""
    roots = [repo_root / "packages", repo_root / "service"]
    # Closure roots are the src trees; index them directly.
    src_roots = sorted(repo_root.glob("packages/*/src")) + sorted(repo_root.glob("service/src"))
    del roots  # replaced by src_roots below
    closure = compute_closure(config, src_roots, repo_root)

    if output_dir.exists():
        shutil.rmtree(output_dir)
    output_dir.mkdir(parents=True)

    for rel in closure.files:
        source = repo_root / rel
        module_parts = rel.split("/src/", 1)[1] if "/src/" in rel else rel
        dest = output_dir / module_parts
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(source, dest)

    excluded = excluded_modules(config)
    prune_inits(output_dir, excluded)
    drop_excluded_files(output_dir, excluded)
    narrow_vocabularies(output_dir, config)
    scrub_shared_references(output_dir, config)
    rewrite_inits(output_dir, config)
    (output_dir / "slice_wiring.py").write_text(generate_wiring(config), encoding="utf-8")
    (output_dir / "slice_schema.json").write_text(
        json.dumps(narrowed_schema(config), indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )

    lockfile_bytes = (repo_root / "uv.lock").read_bytes()
    (output_dir / "sbom.spdx.json").write_text(build_sbom(lockfile_bytes), encoding="utf-8")
    (output_dir / "uv.lock").write_bytes(lockfile_bytes)

    chosen = _chosen_options(config)
    leaks = check_leaks(output_dir, chosen)
    if leaks:
        details = "; ".join(f"{leak.path}: {leak.needle} ({leak.option})" for leak in leaks[:10])
        raise ValueError(f"SLICE-7 leak check failed: {details}")

    components = [m.split(".")[0] for m in closure.modules]
    manifest = build_manifest(
        client_id=client_id,
        build_id=build_id,
        framework_version=framework_version,
        framework_commit=framework_commit,
        config_bytes=config_bytes,
        lockfile_bytes=lockfile_bytes,
        sbom_ref="sbom.spdx.json",
        files=[
            p.relative_to(output_dir).as_posix()
            for p in sorted(output_dir.rglob("*"))
            if p.is_file()
        ],
        components=components,
        test_results=test_results,
        signoff_ref=signoff_ref,
    )
    write_manifest(manifest, output_dir / "manifest.json")
    return {
        "files": len(closure.files),
        "leaks": 0,
        "config_sha256": sha256_hex(config_bytes),
        "chosen_options": sorted(chosen),
        "all_options": sorted(ALL_OPTION_VALUES),
    }
