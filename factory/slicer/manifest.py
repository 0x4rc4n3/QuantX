"""Build manifest (SLICE discipline): identity, hashes, review status.

Layer: factory (private tooling, D-011)
Depends on: slice config + framework commit + lockfile.
Implements: ``build_manifest`` — deterministic JSON manifest with client
ID, build ID, framework version+commit, config SHA-256, lockfile hash,
SBOM reference, test results, and per-component review status.
Review status is `unreviewed` unless a sign-off record from someone
other than the author is attached (P7); the manifest never claims
reviewed/audited/production-ready on its own.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any


@dataclass
class Manifest:
    """Deterministic build manifest for one slice."""

    client_id: str
    build_id: str
    framework_version: str
    framework_commit: str
    config_sha256: str
    lockfile_sha256: str
    sbom_ref: str
    files: list[str] = field(default_factory=list)
    test_results: dict[str, str] = field(default_factory=dict)
    review_status: dict[str, str] = field(default_factory=dict)
    signoff_ref: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "client_id": self.client_id,
            "build_id": self.build_id,
            "framework_version": self.framework_version,
            "framework_commit": self.framework_commit,
            "config_sha256": self.config_sha256,
            "lockfile_sha256": self.lockfile_sha256,
            "sbom_ref": self.sbom_ref,
            "files": self.files,
            "test_results": self.test_results,
            "review_status": self.review_status,
            "signoff_ref": self.signoff_ref,
        }

    def to_json(self) -> str:
        """Canonical JSON: sorted keys — byte-stable for equal manifests."""
        return json.dumps(self.to_dict(), indent=2, sort_keys=True) + "\n"


def sha256_hex(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def build_manifest(
    *,
    client_id: str,
    build_id: str,
    framework_version: str,
    framework_commit: str,
    config_bytes: bytes,
    lockfile_bytes: bytes,
    sbom_ref: str,
    files: list[str],
    components: list[str],
    test_results: dict[str, str] | None = None,
    signoff_ref: str | None = None,
) -> Manifest:
    """Assemble a manifest; every component starts `unreviewed` (P7)."""
    status = "reviewed" if signoff_ref else "unreviewed"
    return Manifest(
        client_id=client_id,
        build_id=build_id,
        framework_version=framework_version,
        framework_commit=framework_commit,
        config_sha256=sha256_hex(config_bytes),
        lockfile_sha256=sha256_hex(lockfile_bytes),
        sbom_ref=sbom_ref,
        files=sorted(files),
        test_results=dict(test_results or {}),
        review_status={component: status for component in sorted(set(components))},
        signoff_ref=signoff_ref,
    )


def write_manifest(manifest: Manifest, path: Path) -> None:
    path.write_text(manifest.to_json(), encoding="utf-8")
