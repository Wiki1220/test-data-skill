#!/usr/bin/env python3

from __future__ import annotations

import math
from collections import Counter
from pathlib import Path
from typing import Any


def build_dataset_profile(
    rows: list[dict[str, Any]],
    field_hints: dict[str, str] | None = None,
) -> dict[str, Any]:
    field_hints = field_hints or {}
    if not rows:
        return {"row_count": 0, "column_count": 0, "fields": {}, "field_order": []}

    field_order = list(rows[0].keys())
    profile = {
        "row_count": len(rows),
        "column_count": len(field_order),
        "field_order": field_order,
        "fields": {},
    }
    for field_name in field_order:
        values = [row.get(field_name) for row in rows]
        kind = field_hints.get(field_name) or _infer_kind(values)
        profile["fields"][field_name] = _summarize_field(values, kind)
    return profile


def build_generation_manifest(
    payload: dict[str, Any],
    backend_family: str,
    output_path: str,
    dataset_profile: dict[str, Any],
    generation_parameters: dict[str, Any],
    validation_summary: dict[str, Any] | None = None,
    unresolved_limitations: list[str] | None = None,
) -> dict[str, Any]:
    return {
        "name": payload.get("name"),
        "backend_family": backend_family,
        "seed": payload.get("seed"),
        "rows_requested": payload.get("rows"),
        "output_path": output_path,
        "dataset_profile": dataset_profile,
        "generation_parameters": generation_parameters,
        "requested_tests": payload.get("tests", []),
        "requested_thresholds": payload.get("thresholds", {}),
        "target_coefficients": payload.get("target_coefficients", {}),
        "validation_summary": validation_summary,
        "unresolved_limitations": unresolved_limitations or [],
    }


def write_manifest(path: Path, manifest: dict[str, Any]) -> None:
    path.write_text(_to_json(manifest), encoding="utf-8")


def _to_json(value: Any) -> str:
    import json

    return json.dumps(value, indent=2, ensure_ascii=True)


def _summarize_field(values: list[Any], kind: str) -> dict[str, Any]:
    missing_count = sum(1 for value in values if value is None or value == "")
    non_missing = [value for value in values if value is not None and value != ""]
    base = {
        "kind": kind,
        "missing_count": missing_count,
        "missing_rate": missing_count / len(values) if values else 0.0,
        "unique_count": len({str(value) for value in non_missing}),
    }
    if not non_missing:
        return base

    if kind in {"numeric", "continuous", "integer", "ordinal", "likert"} and _all_numeric(non_missing):
        numeric_values = [float(value) for value in non_missing]
        variance = _variance(numeric_values)
        base.update(
            {
                "mean": _mean(numeric_values),
                "variance": variance,
                "std": math.sqrt(variance),
                "min": min(numeric_values),
                "max": max(numeric_values),
            }
        )
        if kind in {"ordinal", "likert"}:
            base["distribution"] = _frequencies(non_missing)
        return base

    base["distribution"] = _frequencies(non_missing)
    return base


def _infer_kind(values: list[Any]) -> str:
    non_missing = [value for value in values if value is not None and value != ""]
    if non_missing and _all_numeric(non_missing):
        return "numeric"
    return "categorical"


def _all_numeric(values: list[Any]) -> bool:
    try:
        for value in values:
            float(value)
    except Exception:
        return False
    return True


def _mean(values: list[float]) -> float:
    return sum(values) / len(values) if values else 0.0


def _variance(values: list[float]) -> float:
    if len(values) < 2:
        return 0.0
    mean_value = _mean(values)
    return sum((value - mean_value) ** 2 for value in values) / (len(values) - 1)


def _frequencies(values: list[Any]) -> dict[str, float]:
    counts = Counter(str(value) for value in values)
    total = len(values) or 1
    return {key: count / total for key, count in sorted(counts.items())}
