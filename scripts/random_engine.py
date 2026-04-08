#!/usr/bin/env python3

from __future__ import annotations

import csv
import json
import random
from dataclasses import dataclass
from datetime import date, timedelta
from pathlib import Path
from typing import Any

try:
    from scripts.reporting import build_dataset_profile, build_generation_manifest, write_manifest
except ModuleNotFoundError:
    from reporting import build_dataset_profile, build_generation_manifest, write_manifest


@dataclass(frozen=True)
class ExecutionArtifacts:
    output_path: Path | None
    report_path: Path | None


def build_rng(seed: int | None) -> random.Random:
    return random.Random(seed)


def execute_quick(payload: dict[str, Any], rng: random.Random) -> dict[str, Any]:
    distribution = payload.get("distribution")
    if not isinstance(distribution, dict):
        raise ValueError("quick mode requires a distribution object.")

    dist_type = str(distribution.get("type", "")).strip().lower()
    count = int(payload.get("count", 1))
    if count <= 0:
        raise ValueError("count must be greater than 0.")

    values = [_sample_distribution(distribution, rng) for _ in range(count)]
    return {
        "mode": "quick",
        "count": count,
        "seed": payload.get("seed"),
        "distribution": distribution,
        "values": values,
    }


def execute_structured(
    payload: dict[str, Any],
    rng: random.Random,
    output_dir: Path,
    reports_dir: Path | None = None,
) -> tuple[dict[str, Any], ExecutionArtifacts]:
    rows = int(payload["rows"])
    fields = payload["fields"]
    if rows <= 0:
        raise ValueError("rows must be greater than 0.")
    if not isinstance(fields, list) or not fields:
        raise ValueError("structured mode requires a non-empty fields list.")

    output_format = str(payload.get("output_format", "csv")).strip().lower()
    dataset = [_generate_record(fields, rng, row_index=index) for index in range(rows)]

    output_dir.mkdir(parents=True, exist_ok=True)
    output_path = output_dir / f"{payload.get('name', 'structured_output')}.{output_format}"
    if output_format == "csv":
        _write_csv(output_path, dataset)
    elif output_format == "json":
        output_path.write_text(json.dumps(dataset, indent=2), encoding="utf-8")
    elif output_format == "jsonl":
        with output_path.open("w", encoding="utf-8") as handle:
            for row in dataset:
                handle.write(json.dumps(row, ensure_ascii=True) + "\n")
    else:
        raise ValueError(f"Unsupported output_format: {output_format}")

    report = {
        "mode": "structured",
        "rows": rows,
        "field_count": len(fields),
        "seed": payload.get("seed"),
        "output_format": output_format,
        "output_path": str(output_path),
    }
    if reports_dir is not None:
        reports_dir.mkdir(parents=True, exist_ok=True)
        field_hints = {
            str(field["name"]): str(field.get("type", "")).strip().lower()
            for field in fields
            if "name" in field
        }
        manifest = build_generation_manifest(
            payload=payload,
            backend_family="schema_generator",
            output_path=str(output_path),
            dataset_profile=build_dataset_profile(dataset, field_hints),
            generation_parameters={
                "generator": "schema_generator",
                "fields": fields,
                "output_format": output_format,
            },
        )
        manifest_path = reports_dir / f"{payload.get('name', 'structured_output')}.manifest.json"
        write_manifest(manifest_path, manifest)
        report["manifest_path"] = str(manifest_path)
    return report, ExecutionArtifacts(output_path=output_path, report_path=None)


def _generate_record(fields: list[dict[str, Any]], rng: random.Random, row_index: int) -> dict[str, Any]:
    record: dict[str, Any] = {}
    for field in fields:
        name = str(field["name"])
        record[name] = _sample_field(field, rng, row_index)
    return record


def _sample_field(field: dict[str, Any], rng: random.Random, row_index: int) -> Any:
    field_type = str(field.get("type", "")).strip().lower()
    if field_type == "integer":
        minimum = int(field.get("min", 0))
        maximum = int(field.get("max", 100))
        return rng.randint(minimum, maximum)
    if field_type == "float":
        minimum = float(field.get("min", 0.0))
        maximum = float(field.get("max", 1.0))
        return round(rng.uniform(minimum, maximum), int(field.get("precision", 4)))
    if field_type == "boolean":
        probability = float(field.get("true_probability", 0.5))
        return rng.random() < probability
    if field_type == "categorical":
        values = field.get("values")
        weights = field.get("weights")
        if not isinstance(values, list) or not values:
            raise ValueError(f"categorical field {field.get('name')} requires values.")
        return _weighted_choice(values, weights, rng)
    if field_type == "likert":
        minimum = int(field.get("min", 1))
        maximum = int(field.get("max", 5))
        return rng.randint(minimum, maximum)
    if field_type == "date":
        start = date.fromisoformat(str(field.get("start", "2024-01-01")))
        end = date.fromisoformat(str(field.get("end", "2024-12-31")))
        delta_days = (end - start).days
        if delta_days < 0:
            raise ValueError(f"date field {field.get('name')} has end before start.")
        return (start + timedelta(days=rng.randint(0, delta_days))).isoformat()
    if field_type == "sequence":
        start = int(field.get("start", 1))
        step = int(field.get("step", 1))
        return start + row_index * step
    raise ValueError(f"Unsupported field type: {field_type}")


def _sample_distribution(distribution: dict[str, Any], rng: random.Random) -> Any:
    dist_type = str(distribution.get("type", "")).strip().lower()
    if dist_type == "bernoulli":
        probability = float(distribution["p"])
        return rng.random() < probability
    if dist_type == "randint":
        return rng.randint(int(distribution["min"]), int(distribution["max"]))
    if dist_type == "uniform":
        return rng.uniform(float(distribution["min"]), float(distribution["max"]))
    if dist_type == "normal":
        return rng.gauss(float(distribution["mean"]), float(distribution["sd"]))
    if dist_type == "choice":
        values = distribution.get("values")
        weights = distribution.get("weights")
        if not isinstance(values, list) or not values:
            raise ValueError("choice distribution requires values.")
        return _weighted_choice(values, weights, rng)
    raise ValueError(f"Unsupported distribution type: {dist_type}")


def _weighted_choice(values: list[Any], weights: Any, rng: random.Random) -> Any:
    if weights is None:
        return rng.choice(values)
    if not isinstance(weights, list) or len(weights) != len(values):
        raise ValueError("weights must be a list matching values length.")
    return rng.choices(values, weights=weights, k=1)[0]


def _write_csv(path: Path, rows: list[dict[str, Any]]) -> None:
    if not rows:
        path.write_text("", encoding="utf-8")
        return
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0].keys()))
        writer.writeheader()
        writer.writerows(rows)
