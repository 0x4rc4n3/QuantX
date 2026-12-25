"""SBOM + lockfile copy into the delivery (factory generator).

Layer: factory (private tooling, D-011)
Depends on: committed uv.lock.
Implements: ``build_sbom`` — a deterministic SPDX-style JSON SBOM derived
from the lockfile's package set, plus the lockfile hash the manifest pins.
No network access; the SBOM is a pure function of the lockfile bytes.
"""

from __future__ import annotations

import hashlib
import json
import re


def lockfile_packages(lockfile_bytes: bytes) -> list[dict[str, str]]:
    """Extract (name, version) pairs from a uv.lock byte string."""
    text = lockfile_bytes.decode("utf-8", errors="replace")
    packages: list[dict[str, str]] = []
    for block in text.split("[[package]]")[1:]:
        name = re.search(r'name = "([^"]+)"', block)
        version = re.search(r'version = "([^"]+)"', block)
        if name and version:
            packages.append({"name": name.group(1), "version": version.group(1)})
    packages.sort(key=lambda p: (p["name"], p["version"]))
    return packages


def build_sbom(lockfile_bytes: bytes) -> str:
    """Deterministic SBOM JSON for the locked dependency set."""
    doc = {
        "spdxVersion": "SPDX-2.3",
        "dataLicense": "CC0-1.0",
        "name": "quantx-slice-dependencies",
        "documentNamespace": "https://quantx.local/sbom/"
        + hashlib.sha256(lockfile_bytes).hexdigest()[:16],
        "packages": [
            {
                "name": pkg["name"],
                "versionInfo": pkg["version"],
                "SPDXID": "SPDXRef-Package-" + re.sub(r"[^A-Za-z0-9.-]", "-", pkg["name"]),
            }
            for pkg in lockfile_packages(lockfile_bytes)
        ],
    }
    return json.dumps(doc, indent=2, sort_keys=True) + "\n"
