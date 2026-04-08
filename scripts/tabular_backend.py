#!/usr/bin/env python3

from __future__ import annotations

import csv
import json
import math
import random
from pathlib import Path
from typing import Any

try:
    from scripts.reporting import build_dataset_profile, build_generation_manifest, write_manifest
except ModuleNotFoundError:
    from reporting import build_dataset_profile, build_generation_manifest, write_manifest


SUPPORTED_TABULAR_TESTS = {
    "mean_delta",
    "std_delta",
    "category_distribution_l1",
    "ks_statistic",
}


def execute_tabular_fit(
    payload: dict[str, Any],
    rng: random.Random,
    output_dir: Path,
    reports_dir: Path,
) -> dict[str, Any]:
    source_path = _require_csv_path(payload)
    rows = _read_csv_rows(source_path)
    if not rows:
        raise ValueError("observed_data_path points to an empty CSV.")

    target_rows = int(payload["rows"])
    schema = _infer_schema(rows, _field_kind_hints(payload.get("fields", [])))
    synthetic = [_sample_row(schema, rng) for _ in range(target_rows)]

    output_dir.mkdir(parents=True, exist_ok=True)
    dataset_path = output_dir / f"{payload.get('name', 'fit_output')}.csv"
    _write_csv(dataset_path, synthetic)

    evaluation = evaluate_tabular_dataset(
        observed_rows=rows,
        candidate_rows=synthetic,
        tests=payload.get("tests", []),
        thresholds=payload.get("thresholds", {}),
    )

    report = {
        "mode": "fit",
        "backend_family": "tabular_fit_workflow",
        "observed_data_path": str(source_path),
        "generated_rows": target_rows,
        "output_path": str(dataset_path),
        "schema": schema,
        "evaluation": evaluation,
    }
    dataset_profile = build_dataset_profile(synthetic, _field_kind_hints(payload.get("fields", [])))
    manifest = build_generation_manifest(
        payload=payload,
        backend_family="tabular_fit_workflow",
        output_path=str(dataset_path),
        dataset_profile=dataset_profile,
        generation_parameters={
            "source": "empirical_tabular_fit",
            "observed_data_path": str(source_path),
            "schema": schema,
        },
        validation_summary=evaluation,
    )
    reports_dir.mkdir(parents=True, exist_ok=True)
    report_path = reports_dir / f"{payload.get('name', 'fit_output')}.tabular.json"
    report_path.write_text(json.dumps(report, indent=2, ensure_ascii=True), encoding="utf-8")
    manifest_path = reports_dir / f"{payload.get('name', 'fit_output')}.manifest.json"
    write_manifest(manifest_path, manifest)
    report["evaluation_report_path"] = str(report_path)
    report["manifest_path"] = str(manifest_path)
    return report


def execute_tabular_validate(payload: dict[str, Any], reports_dir: Path) -> dict[str, Any]:
    source_path = _require_csv_path(payload)
    rows = _read_csv_rows(source_path)
    if not rows:
        raise ValueError("observed_data_path points to an empty CSV.")

    validation = {
        "supported_tests": sorted(SUPPORTED_TABULAR_TESTS),
        "requested_tests": payload.get("tests", []),
        "thresholds": payload.get("thresholds", {}),
        "row_count": len(rows),
        "schema": _infer_schema(rows, _field_kind_hints(payload.get("fields", []))),
        "notes": [
            "validate mode without a comparison dataset only verifies schema-level availability and threshold declarations.",
            "Use fit mode or provide a comparison target to run distribution comparison metrics.",
        ],
    }
    reports_dir.mkdir(parents=True, exist_ok=True)
    report_path = reports_dir / f"{payload.get('name', 'validate_output')}.validate.json"
    report_path.write_text(json.dumps(validation, indent=2, ensure_ascii=True), encoding="utf-8")
    validation["report_path"] = str(report_path)
    return validation


def evaluate_tabular_dataset(
    observed_rows: list[dict[str, str]],
    candidate_rows: list[dict[str, Any]],
    tests: list[Any],
    thresholds: dict[str, Any],
) -> dict[str, Any]:
    observed_schema = _infer_schema(observed_rows)
    candidate_normalized = [{key: str(value) for key, value in row.items()} for row in candidate_rows]
    metrics: dict[str, Any] = {}
    pass_fail: dict[str, Any] = {}

    requested_tests = {str(test) for test in tests} if tests else SUPPORTED_TABULAR_TESTS
    for column, info in observed_schema.items():
        if info["kind"] == "numeric":
            observed_values = [float(row[column]) for row in observed_rows]
            candidate_values = [float(row[column]) for row in candidate_normalized]
            column_metrics: dict[str, float] = {}
            if "mean_delta" in requested_tests:
                column_metrics["mean_delta"] = abs(_mean(observed_values) - _mean(candidate_values))
            if "std_delta" in requested_tests:
                column_metrics["std_delta"] = abs(_stddev(observed_values) - _stddev(candidate_values))
            if "ks_statistic" in requested_tests:
                column_metrics["ks_statistic"] = _ks_statistic(observed_values, candidate_values)
            metrics[column] = column_metrics
        else:
            if "category_distribution_l1" in requested_tests:
                observed_counts = _category_frequencies([row[column] for row in observed_rows])
                candidate_counts = _category_frequencies([row[column] for row in candidate_normalized])
                metrics[column] = {
                    "category_distribution_l1": _distribution_l1(observed_counts, candidate_counts)
                }

    for column, column_metrics in metrics.items():
        pass_fail[column] = {}
        for metric_name, metric_value in column_metrics.items():
            threshold = thresholds.get(metric_name)
            if threshold is None:
                pass_fail[column][metric_name] = None
            else:
                pass_fail[column][metric_name] = metric_value <= float(threshold)

    return {
        "requested_tests": sorted(requested_tests),
        "supported_tests": sorted(SUPPORTED_TABULAR_TESTS),
        "metrics": metrics,
        "pass_fail": pass_fail,
    }


def _require_csv_path(payload: dict[str, Any]) -> Path:
    raw_path = payload.get("observed_data_path")
    if not isinstance(raw_path, str) or not raw_path.strip():
        raise ValueError("observed_data_path is required for tabular backend execution.")
    path = Path(raw_path).expanduser()
    if not path.is_absolute():
        path = Path.cwd() / path
    if not path.exists():
        raise ValueError(f"observed_data_path does not exist: {path}")
    return path


def _read_csv_rows(path: Path) -> list[dict[str, str]]:
    with path.open("r", encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle))


def _write_csv(path: Path, rows: list[dict[str, Any]]) -> None:
    if not rows:
        path.write_text("", encoding="utf-8")
        return
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0].keys()))
        writer.writeheader()
        writer.writerows(rows)


def _infer_schema(rows: list[dict[str, str]], field_hints: dict[str, str] | None = None) -> dict[str, dict[str, Any]]:
    schema: dict[str, dict[str, Any]] = {}
    field_hints = field_hints or {}
    columns = list(rows[0].keys())
    for column in columns:
        values = [row[column] for row in rows]
        hinted_kind = field_hints.get(column)
        treat_as_categorical = hinted_kind in {"categorical", "boolean", "likert", "ordinal"}
        if not treat_as_categorical and _is_numeric_column(values):
            numeric_values = [float(value) for value in values]
            schema[column] = {
                "kind": "numeric",
                "mean": _mean(numeric_values),
                "std": _stddev(numeric_values),
                "min": min(numeric_values),
                "max": max(numeric_values),
            }
        else:
            kind = hinted_kind if hinted_kind in {"categorical", "boolean", "likert", "ordinal"} else "categorical"
            schema[column] = {
                "kind": kind,
                "frequencies": _category_frequencies(values),
            }
    return schema


def _field_kind_hints(fields: list[dict[str, Any]]) -> dict[str, str]:
    hints: dict[str, str] = {}
    for field in fields:
        name = field.get("name")
        field_type = field.get("type")
        if isinstance(name, str) and isinstance(field_type, str):
            hints[name] = field_type.strip().lower()
    return hints


def _sample_row(schema: dict[str, dict[str, Any]], rng: random.Random) -> dict[str, Any]:
    row: dict[str, Any] = {}
    for column, info in schema.items():
        if info["kind"] == "numeric":
            value = rng.gauss(float(info["mean"]), max(float(info["std"]), 1e-9))
            clipped = min(max(value, float(info["min"])), float(info["max"]))
            row[column] = round(clipped, 6)
        else:
            categories = list(info["frequencies"].keys())
            weights = list(info["frequencies"].values())
            sampled = rng.choices(categories, weights=weights, k=1)[0]
            if info["kind"] in {"likert", "ordinal"} and _is_numeric_column(categories):
                row[column] = int(float(sampled))
            elif info["kind"] == "boolean":
                row[column] = str(sampled).lower() in {"1", "true", "yes"}
            else:
                row[column] = sampled
    return row


def _is_numeric_column(values: list[str]) -> bool:
    try:
        for value in values:
            float(value)
    except Exception:
        return False
    return True


def _mean(values: list[float]) -> float:
    return sum(values) / len(values) if values else 0.0


def _stddev(values: list[float]) -> float:
    if len(values) < 2:
        return 0.0
    mean_value = _mean(values)
    variance = sum((value - mean_value) ** 2 for value in values) / (len(values) - 1)
    return math.sqrt(variance)


def _category_frequencies(values: list[str]) -> dict[str, float]:
    counts: dict[str, int] = {}
    for value in values:
        counts[value] = counts.get(value, 0) + 1
    total = len(values) or 1
    return {key: count / total for key, count in sorted(counts.items())}


def _distribution_l1(left: dict[str, float], right: dict[str, float]) -> float:
    keys = sorted(set(left) | set(right))
    return sum(abs(left.get(key, 0.0) - right.get(key, 0.0)) for key in keys)


def _ks_statistic(left: list[float], right: list[float]) -> float:
    left_sorted = sorted(left)
    right_sorted = sorted(right)
    points = sorted(set(left_sorted + right_sorted))
    statistic = 0.0
    for point in points:
        left_cdf = _empirical_cdf(left_sorted, point)
        right_cdf = _empirical_cdf(right_sorted, point)
        statistic = max(statistic, abs(left_cdf - right_cdf))
    return statistic


def _empirical_cdf(sorted_values: list[float], point: float) -> float:
    count = 0
    for value in sorted_values:
        if value <= point:
            count += 1
        else:
            break
    return count / len(sorted_values) if sorted_values else 0.0
