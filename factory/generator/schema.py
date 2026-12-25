"""SLICE-4: narrowed schema — the slice accepts only its own options.

Layer: factory (private tooling, D-011)
Depends on: validated source config (service validator rules E1-E8/W1-W12).
Implements: ``narrowed_schema`` + ``validate_slice_config``. The narrowed
schema pins mode/algorithms/custody/state to the slice's frozen choices;
a delivered config naming an unchosen option fails validation here even
before the full service validator runs.
"""

from __future__ import annotations

import copy
from typing import Any


def narrowed_schema(config: dict[str, Any]) -> dict[str, Any]:
    """Freeze a config's chosen options into its narrowed schema."""
    algorithms = config.get("algorithms", {}) or {}
    return {
        "mode": config.get("mode", "HYBRID"),
        "algorithms": copy.deepcopy(algorithms),
        "custody_backend": str((config.get("custody", {}) or {}).get("backend", "memory_raw")),
        "state_backend": str((config.get("state", {}) or {}).get("backend", "memory")),
        "second_factor": sorted(str(f) for f in (config.get("second_factor") or [])),
    }


def validate_slice_config(config: dict[str, Any], schema: dict[str, Any]) -> list[str]:
    """Return validation errors; empty list means the config fits the slice."""
    errors: list[str] = []
    if config.get("mode", "HYBRID") != schema["mode"]:
        errors.append(
            f"SLICE-4: mode {config.get('mode')!r} does not match slice mode {schema['mode']!r}"
        )
    algorithms = config.get("algorithms", {}) or {}
    for group in ("signature", "kem"):
        chosen = schema["algorithms"].get(group, {}) or {}
        offered = algorithms.get(group, {}) or {}
        for slot in ("classical", "pqc"):
            if offered.get(slot) != chosen.get(slot):
                errors.append(
                    f"SLICE-4: algorithms.{group}.{slot}={offered.get(slot)!r} "
                    f"is not the slice choice {chosen.get(slot)!r}"
                )
    custody = str((config.get("custody", {}) or {}).get("backend", "memory_raw"))
    if custody != schema["custody_backend"]:
        errors.append(
            f"SLICE-4: custody backend {custody!r} is not the slice choice "
            f"{schema['custody_backend']!r}"
        )
    state = str((config.get("state", {}) or {}).get("backend", "memory"))
    if state != schema["state_backend"]:
        errors.append(
            f"SLICE-4: state backend {state!r} is not the slice choice "
            f"{schema['state_backend']!r}"
        )
    return errors
