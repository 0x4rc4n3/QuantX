"""CVE/fix rebuild of affected slices + release notes (factory release).

Layer: factory (private tooling, D-011)
Depends on: release.build_slice.
Implements: ``rebuild_affected`` — given the previous slice manifest and
a framework change (new commit), rebuilds the slice from the same config
bytes and reports the file-level diff. Generated output is never
hand-edited (SLICE-6); fixes land in the private repo and slices rebuild.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from factory.release.build_slice import build_slice


def rebuild_affected(
    *,
    config: dict[str, Any],
    config_bytes: bytes,
    repo_root: Path,
    output_dir: Path,
    previous_manifest: Path,
    new_commit: str,
    framework_version: str,
) -> dict[str, Any]:
    """Rebuild from the same config; diff file lists vs the old manifest."""
    previous = json.loads(previous_manifest.read_text(encoding="utf-8"))
    result = build_slice(
        config=config,
        config_bytes=config_bytes,
        repo_root=repo_root,
        output_dir=output_dir,
        client_id=str(previous["client_id"]),
        build_id=str(previous["build_id"]),
        framework_version=framework_version,
        framework_commit=new_commit,
    )
    new_manifest = json.loads((output_dir / "manifest.json").read_text(encoding="utf-8"))
    old_files = set(previous.get("files", []))
    new_files = set(new_manifest.get("files", []))
    return {
        "added": sorted(new_files - old_files),
        "removed": sorted(old_files - new_files),
        "framework_commit_before": previous.get("framework_commit"),
        "framework_commit_after": new_commit,
        "build": result,
    }
