#!/usr/bin/env python3

from __future__ import annotations

import csv
import json
import math
import random
import subprocess
import tempfile
from pathlib import Path
from statistics import NormalDist
from typing import Any

import numpy as np

try:
    from scripts.reporting import build_dataset_profile, build_generation_manifest, write_manifest
except ModuleNotFoundError:
    from reporting import build_dataset_profile, build_generation_manifest, write_manifest


PSYCHOMETRIC_TESTS = {
    "cronbach_alpha",
    "cfa_fit",
    "path_significance",
    "indirect_effect",
    "interaction_significance",
    "confidence_interval_width",
    "parameter_coverage",
    "bootstrap_stability",
}


def execute_sem_fit(
    payload: dict[str, Any],
    rng: random.Random,
    output_dir: Path,
    reports_dir: Path,
) -> dict[str, Any]:
    constructs = _require_constructs(payload)
    structural_model = _require_structural_model(payload)
    tests = _normalize_tests(payload.get("tests", []))
    thresholds = payload.get("thresholds", {})
    if not thresholds:
        raise ValueError("thresholds are required for SEM generation.")

    output_dir.mkdir(parents=True, exist_ok=True)
    reports_dir.mkdir(parents=True, exist_ok=True)

    iteration_budget = int(payload.get("max_iterations", 12))
    bootstrap_samples = int(payload.get("bootstrap_samples", 200))
    best_candidate: dict[str, Any] | None = None
    current_structural_model = json.loads(json.dumps(structural_model))
    iteration_history: list[dict[str, Any]] = []

    for iteration in range(1, iteration_budget + 1):
        candidate_seed = rng.randint(1, 10**9)
        dataset = generate_survey_dataset(
            payload=payload,
            seed=candidate_seed,
            rows=int(payload["rows"]),
            constructs=constructs,
            structural_model=current_structural_model,
        )
        candidate_path = output_dir / f"{payload.get('name', 'sem_fit')}.iter{iteration}.csv"
        _write_csv(candidate_path, dataset)

        validation_payload = {
            "name": f"{payload.get('name', 'sem_fit')}_iter{iteration}",
            "mode_hint": "validate",
            "observed_data_path": str(candidate_path),
            "constructs": constructs,
            "lavaan_model": payload.get("lavaan_model") or _build_lavaan_model(constructs),
            "composite_model": _build_composite_model(payload, current_structural_model),
            "tests": tests,
            "bootstrap_samples": bootstrap_samples,
            "target_coefficients": payload.get("target_coefficients", {}),
        }
        validation_result = _run_sem_validation(validation_payload)
        evaluation = evaluate_sem_result(validation_result, thresholds, tests)
        candidate_summary = {
            "iteration": iteration,
            "seed": candidate_seed,
            "output_path": str(candidate_path),
            "dataset": dataset,
            "structural_model": json.loads(json.dumps(current_structural_model)),
            "validation": validation_result,
            "evaluation": evaluation,
        }
        iteration_history.append(
            {
                "iteration": iteration,
                "seed": candidate_seed,
                "passed_count": evaluation["passed_count"],
                "all_passed": evaluation["all_passed"],
                "coefficients": dict(current_structural_model.get("coefficients", {})),
            }
        )
        if best_candidate is None or evaluation["passed_count"] > best_candidate["evaluation"]["passed_count"]:
            best_candidate = candidate_summary
        if evaluation["all_passed"]:
            break
        current_structural_model = _calibrate_structural_model(
            structural_model=current_structural_model,
            validation_result=validation_result,
            target_coefficients=payload.get("target_coefficients", {}),
            evaluation=evaluation,
        )

    assert best_candidate is not None
    report = {
        "mode": "fit",
        "backend_family": "psychometrics_sem_workflow",
        "status": "completed" if best_candidate["evaluation"]["all_passed"] else "unmet_constraints",
        "requested_tests": tests,
        "thresholds": thresholds,
        "iterations_used": best_candidate["iteration"],
        "iteration_budget": iteration_budget,
        "iteration_history": iteration_history,
        "output_path": best_candidate["output_path"],
        "validation": best_candidate["validation"],
        "evaluation": best_candidate["evaluation"],
    }
    field_hints = _field_hints_for_sem_payload(payload)
    dataset_profile = build_dataset_profile(best_candidate["dataset"], field_hints)
    manifest = build_generation_manifest(
        payload=payload,
        backend_family="psychometrics_sem_workflow",
        output_path=best_candidate["output_path"],
        dataset_profile=dataset_profile,
        generation_parameters={
            "generator": "latent_score_sem_generator",
            "constructs": constructs,
            "structural_model": best_candidate["structural_model"],
            "scale": payload.get("scale", {"min": 1, "max": 5}),
            "observed_fields": payload.get("observed_fields", []),
            "bootstrap_samples": bootstrap_samples,
            "iterations_used": best_candidate["iteration"],
            "max_iterations": iteration_budget,
            "iteration_history": iteration_history,
        },
        validation_summary=best_candidate["evaluation"],
        unresolved_limitations=[] if best_candidate["evaluation"]["all_passed"] else ["not_all_constraints_were_satisfied"],
    )
    report_path = reports_dir / f"{payload.get('name', 'sem_fit')}.sem_fit.json"
    report_path.write_text(json.dumps(report, indent=2, ensure_ascii=True), encoding="utf-8")
    manifest_path = reports_dir / f"{payload.get('name', 'sem_fit')}.manifest.json"
    write_manifest(manifest_path, manifest)
    report["report_path"] = str(report_path)
    report["manifest_path"] = str(manifest_path)
    return report


def execute_sem_validate(payload: dict[str, Any], reports_dir: Path) -> dict[str, Any]:
    reports_dir.mkdir(parents=True, exist_ok=True)
    tests = _normalize_tests(payload.get("tests", []))
    result = _run_sem_validation(payload)
    report = {
        "backend_family": "psychometrics_sem_workflow",
        "mode": "validate",
        "tests": tests,
        "supported_tests": sorted(PSYCHOMETRIC_TESTS),
        "result": result,
    }
    report_path = reports_dir / f"{payload.get('name', 'sem_validate')}.sem.json"
    report_path.write_text(json.dumps(report, indent=2, ensure_ascii=True), encoding="utf-8")
    report["report_path"] = str(report_path)
    return report


def _run_sem_validation(payload: dict[str, Any]) -> dict[str, Any]:
    rscript = find_rscript()
    if not rscript:
        raise RuntimeError("Rscript is not available. Install the SEM toolchain first.")

    observed_path = _require_observed_path(payload)
    constructs = payload.get("constructs", [])
    lavaan_model = payload.get("lavaan_model")
    tests = _normalize_tests(payload.get("tests", []))
    composite_model = payload.get("composite_model", {})
    target_coefficients = payload.get("target_coefficients", {})
    bootstrap_samples = int(payload.get("bootstrap_samples", 200))

    if not constructs and "cronbach_alpha" in tests:
        raise ValueError("constructs are required for cronbach_alpha.")
    if "cfa_fit" in tests and (not isinstance(lavaan_model, str) or not lavaan_model.strip()):
        raise ValueError("lavaan_model is required for cfa_fit.")

    with tempfile.TemporaryDirectory() as temp_dir:
        spec_path = Path(temp_dir) / "spec.json"
        output_path = Path(temp_dir) / "sem_result.json"
        spec = {
            "observed_data_path": str(observed_path),
            "constructs": constructs,
            "lavaan_model": lavaan_model,
            "tests": tests,
            "composite_model": composite_model,
            "target_coefficients": target_coefficients,
            "bootstrap_samples": bootstrap_samples,
        }
        spec_path.write_text(json.dumps(spec, ensure_ascii=True), encoding="utf-8")
        command = [rscript, str(Path(__file__).resolve().parent / "run_sem_validate.R"), str(spec_path), str(output_path)]
        completed = subprocess.run(command, capture_output=True, text=True, check=False)
        if completed.returncode != 0:
            raise RuntimeError(completed.stderr.strip() or completed.stdout.strip() or "SEM validation failed.")
        return json.loads(output_path.read_text(encoding="utf-8"))


def generate_survey_dataset(
    payload: dict[str, Any],
    seed: int,
    rows: int,
    constructs: list[dict[str, Any]],
    structural_model: dict[str, Any],
) -> list[dict[str, Any]]:
    rng = np.random.default_rng(seed)
    scale = payload.get("scale", {"min": 1, "max": 5})
    scale_min = int(scale.get("min", 1))
    scale_max = int(scale.get("max", 5))

    construct_map = {str(construct["name"]): construct for construct in constructs}
    predictor = structural_model["predictor"]
    mediator = structural_model["mediator"]
    outcome = structural_model["outcome"]
    moderator = structural_model.get("moderator")

    exogenous_names = [predictor]
    if moderator:
        exogenous_names.append(moderator)
    for construct_name in construct_map:
        if construct_name not in {mediator, outcome, *exogenous_names}:
            exogenous_names.append(construct_name)

    exogenous_scores = _generate_exogenous_latents(
        rng=rng,
        names=exogenous_names,
        correlations=structural_model.get("correlations", {}),
        rows=rows,
    )

    coefficients = structural_model.get("coefficients", {})
    mediator_error_sd = float(structural_model.get("error_sd", {}).get(mediator, 0.7))
    outcome_error_sd = float(structural_model.get("error_sd", {}).get(outcome, 0.7))

    latent_scores: dict[str, np.ndarray] = dict(exogenous_scores)
    latent_scores[mediator] = (
        float(coefficients.get("a", 0.6)) * latent_scores[predictor]
        + rng.normal(0.0, mediator_error_sd, rows)
    )

    outcome_scores = float(coefficients.get("c_prime", 0.15)) * latent_scores[predictor]
    outcome_scores = outcome_scores + float(coefficients.get("b", 0.55)) * latent_scores[mediator]
    if moderator:
        outcome_scores = outcome_scores + float(coefficients.get("w_main", 0.25)) * latent_scores[moderator]
        outcome_scores = outcome_scores + float(coefficients.get("interaction", 0.2)) * (
            latent_scores[predictor] * latent_scores[moderator]
        )
    latent_scores[outcome] = outcome_scores + rng.normal(0.0, outcome_error_sd, rows)

    dataset: list[dict[str, Any]] = []
    item_values: dict[str, np.ndarray] = {}
    for construct in constructs:
        latent = latent_scores[str(construct["name"])]
        item_names = [str(name) for name in construct["items"]]
        loadings = construct.get("loadings") or [0.82 for _ in item_names]
        if len(loadings) != len(item_names):
            raise ValueError(f"construct {construct['name']} must have one loading per item.")
        error_sd = float(construct.get("item_error_sd", 0.55))
        for item_name, loading in zip(item_names, loadings):
            item_continuous = float(loading) * latent + rng.normal(0.0, error_sd, rows)
            item_values[item_name] = _discretize_likert(item_continuous, scale_min, scale_max)

    observed_fields = payload.get("observed_fields", [])
    observed_values = _generate_observed_fields(
        observed_fields=observed_fields,
        latent_scores=latent_scores,
        rng=rng,
    )

    for row_index in range(rows):
        record = {}
        for construct in constructs:
            for item_name in construct["items"]:
                record[str(item_name)] = int(item_values[str(item_name)][row_index])
        for field_name, values in observed_values.items():
            record[field_name] = _pythonize(values[row_index])
        dataset.append(record)
    return dataset


def evaluate_sem_result(result: dict[str, Any], thresholds: dict[str, Any], tests: list[str]) -> dict[str, Any]:
    details: dict[str, Any] = {}
    passed_count = 0
    total = 0

    if "cronbach_alpha" in tests:
        total += 1
        alpha_threshold = float(thresholds.get("cronbach_alpha", 0.7))
        alpha_values = result.get("cronbach_alpha", {})
        all_pass = bool(alpha_values) and all(float(value) >= alpha_threshold for value in alpha_values.values())
        details["cronbach_alpha"] = {
            "threshold": alpha_threshold,
            "values": alpha_values,
            "passed": all_pass,
        }
        passed_count += int(all_pass)

    if "cfa_fit" in tests:
        total += 1
        cfa_thresholds = thresholds.get("cfa_fit", {})
        cfa_result = result.get("cfa_fit", {})
        cfi_min = float(cfa_thresholds.get("cfi_min", 0.9))
        tli_min = float(cfa_thresholds.get("tli_min", 0.9))
        rmsea_max = float(cfa_thresholds.get("rmsea_max", 0.08))
        srmr_max = float(cfa_thresholds.get("srmr_max", 0.08))
        cfa_pass = (
            cfa_result.get("cfi", 0.0) >= cfi_min
            and cfa_result.get("tli", 0.0) >= tli_min
            and cfa_result.get("rmsea", 1.0) <= rmsea_max
            and cfa_result.get("srmr", 1.0) <= srmr_max
        )
        details["cfa_fit"] = {
            "thresholds": {
                "cfi_min": cfi_min,
                "tli_min": tli_min,
                "rmsea_max": rmsea_max,
                "srmr_max": srmr_max,
            },
            "values": cfa_result,
            "passed": cfa_pass,
        }
        passed_count += int(cfa_pass)

    if "path_significance" in tests:
        total += 1
        path_thresholds = thresholds.get("path_significance", {})
        max_p_default = float(path_thresholds.get("default_max_p", 0.05)) if isinstance(path_thresholds, dict) else float(path_thresholds)
        path_result = result.get("path_significance", {})
        path_pass = True
        path_detail: dict[str, Any] = {}
        for path_name, path_info in path_result.items():
            max_p = float(path_thresholds.get(path_name, max_p_default)) if isinstance(path_thresholds, dict) else max_p_default
            passed = float(path_info.get("p_value", 1.0)) <= max_p
            path_detail[path_name] = {"max_p": max_p, "value": path_info, "passed": passed}
            path_pass = path_pass and passed
        details["path_significance"] = {"paths": path_detail, "passed": path_pass}
        passed_count += int(path_pass)

    if "indirect_effect" in tests:
        total += 1
        indirect = result.get("indirect_effect", {})
        indirect_thresholds = thresholds.get("indirect_effect", {})
        require_excludes_zero = bool(indirect_thresholds.get("ci_excludes_zero", True)) if isinstance(indirect_thresholds, dict) else bool(indirect_thresholds)
        indirect_pass = bool(indirect) and (not require_excludes_zero or bool(indirect.get("ci_excludes_zero")))
        details["indirect_effect"] = {
            "thresholds": {"ci_excludes_zero": require_excludes_zero},
            "value": indirect,
            "passed": indirect_pass,
        }
        passed_count += int(indirect_pass)

    if "interaction_significance" in tests:
        total += 1
        interaction = result.get("interaction_significance", {})
        interaction_thresholds = thresholds.get("interaction_significance", {})
        max_p = float(interaction_thresholds.get("max_p", 0.05)) if isinstance(interaction_thresholds, dict) else float(interaction_thresholds)
        interaction_pass = bool(interaction) and float(interaction.get("p_value", 1.0)) <= max_p
        details["interaction_significance"] = {
            "thresholds": {"max_p": max_p},
            "value": interaction,
            "passed": interaction_pass,
        }
        passed_count += int(interaction_pass)

    if "confidence_interval_width" in tests:
        total += 1
        widths = result.get("confidence_interval_width", {})
        width_thresholds = thresholds.get("confidence_interval_width", {})
        width_pass = True
        width_detail: dict[str, Any] = {}
        for metric_name, metric_value in widths.items():
            max_width = width_thresholds.get(metric_name)
            if max_width is None:
                continue
            passed = float(metric_value) <= float(max_width)
            width_detail[metric_name] = {"max_width": float(max_width), "value": metric_value, "passed": passed}
            width_pass = width_pass and passed
        details["confidence_interval_width"] = {"metrics": width_detail, "passed": width_pass}
        passed_count += int(width_pass)

    if "parameter_coverage" in tests:
        total += 1
        coverage = result.get("parameter_coverage", {})
        coverage_pass = bool(coverage) and all(bool(value.get("covered")) for value in coverage.values())
        details["parameter_coverage"] = {"values": coverage, "passed": coverage_pass}
        passed_count += int(coverage_pass)

    if "bootstrap_stability" in tests:
        total += 1
        stability = result.get("bootstrap_stability", {})
        stability_thresholds = thresholds.get("bootstrap_stability", {})
        stability_pass = True
        stability_detail: dict[str, Any] = {}
        for metric_name, info in stability.items():
            max_sd = stability_thresholds.get(metric_name)
            if max_sd is None:
                continue
            passed = float(info.get("sd", math.inf)) <= float(max_sd)
            stability_detail[metric_name] = {"max_sd": float(max_sd), "value": info, "passed": passed}
            stability_pass = stability_pass and passed
        details["bootstrap_stability"] = {"metrics": stability_detail, "passed": stability_pass}
        passed_count += int(stability_pass)

    return {
        "all_passed": passed_count == total and total > 0,
        "passed_count": passed_count,
        "total_checks": total,
        "details": details,
    }


def find_rscript() -> str | None:
    candidates = [
        "/opt/homebrew/bin/Rscript",
        "/opt/homebrew/Cellar/r/4.5.3/bin/Rscript",
        "/opt/homebrew/lib/R/bin/Rscript",
    ]
    for candidate in candidates:
        if Path(candidate).exists():
            return candidate
    return None


def _normalize_tests(raw_tests: list[Any]) -> list[str]:
    return [str(item).lower() for item in raw_tests]


def _require_observed_path(payload: dict[str, Any]) -> Path:
    raw = payload.get("observed_data_path")
    if not isinstance(raw, str) or not raw.strip():
        raise ValueError("observed_data_path is required for SEM validation.")
    path = Path(raw)
    if not path.is_absolute():
        path = Path.cwd() / path
    if not path.exists():
        raise ValueError(f"observed_data_path does not exist: {path}")
    return path


def _require_constructs(payload: dict[str, Any]) -> list[dict[str, Any]]:
    constructs = payload.get("constructs")
    if not isinstance(constructs, list) or not constructs:
        raise ValueError("constructs are required for SEM generation.")
    return constructs


def _require_structural_model(payload: dict[str, Any]) -> dict[str, Any]:
    structural_model = payload.get("structural_model")
    if not isinstance(structural_model, dict):
        raise ValueError("structural_model is required for SEM generation.")
    for key in ("predictor", "mediator", "outcome"):
        if not isinstance(structural_model.get(key), str) or not structural_model.get(key):
            raise ValueError(f"structural_model.{key} is required.")
    return structural_model


def _build_composite_model(payload: dict[str, Any], structural_model: dict[str, Any]) -> dict[str, Any]:
    controls = payload.get("controls", [])
    if not isinstance(controls, list):
        controls = []
    model = {
        "predictor": structural_model["predictor"],
        "mediator": structural_model["mediator"],
        "outcome": structural_model["outcome"],
        "controls": controls,
    }
    moderator = structural_model.get("moderator")
    if moderator:
        model["moderator"] = moderator
    return model


def _calibrate_structural_model(
    structural_model: dict[str, Any],
    validation_result: dict[str, Any],
    target_coefficients: dict[str, Any],
    evaluation: dict[str, Any],
) -> dict[str, Any]:
    updated = json.loads(json.dumps(structural_model))
    coefficients = updated.setdefault("coefficients", {})

    path_result = validation_result.get("path_significance", {})
    coverage_result = validation_result.get("parameter_coverage", {})

    def nudged(current: float, target: float, observed: float, strength: float = 0.75) -> float:
        error = target - observed
        return current + strength * error

    predictor = updated["predictor"]
    mediator = updated["mediator"]
    outcome = updated["outcome"]
    moderator = updated.get("moderator")

    a_key = f"{mediator}~{predictor}"
    if a_key in target_coefficients and a_key in path_result:
        current = float(coefficients.get("a", 0.6))
        observed = float(path_result[a_key]["estimate"])
        coefficients["a"] = _clamp(nudged(current, float(target_coefficients[a_key]), observed), 0.05, 1.5)

    interaction_key = f"{outcome}~{predictor}:{moderator}" if moderator else None
    if interaction_key and interaction_key in target_coefficients and interaction_key in path_result:
        current = float(coefficients.get("interaction", 0.2))
        observed = float(path_result[interaction_key]["estimate"])
        coefficients["interaction"] = _clamp(nudged(current, float(target_coefficients[interaction_key]), observed), -1.5, 1.5)

    indirect_target = target_coefficients.get("indirect_effect")
    if indirect_target is not None:
        indirect_value = validation_result.get("indirect_effect", {}).get("estimate")
        if indirect_value is not None:
            current_a = float(coefficients.get("a", 0.6))
            current_b = float(coefficients.get("b", 0.55))
            current_product = max(current_a * current_b, 1e-6)
            ratio = math.sqrt(max(float(indirect_target), 1e-6) / current_product)
            ratio = _clamp(ratio, 0.7, 1.3)
            coefficients["a"] = _clamp(current_a * ratio, 0.05, 1.5)
            coefficients["b"] = _clamp(current_b * ratio, 0.05, 1.5)

    if not evaluation["details"].get("path_significance", {}).get("passed", True):
        mediator_path = path_result.get(f"{outcome}~{mediator}")
        if mediator_path is not None and float(mediator_path.get("p_value", 1.0)) > 0.05:
            coefficients["b"] = _clamp(float(coefficients.get("b", 0.55)) + 0.08, 0.05, 1.5)

    if moderator and not evaluation["details"].get("interaction_significance", {}).get("passed", True):
        coefficients["interaction"] = _clamp(float(coefficients.get("interaction", 0.2)) + 0.05, -1.5, 1.5)

    if "indirect_effect" in coverage_result and not coverage_result["indirect_effect"].get("covered", True):
        target = float(coverage_result["indirect_effect"]["target"])
        lower = float(coverage_result["indirect_effect"]["ci_lower"])
        upper = float(coverage_result["indirect_effect"]["ci_upper"])
        midpoint = (lower + upper) / 2
        scale = _clamp(math.sqrt(max(target, 1e-6) / max(midpoint, 1e-6)), 0.75, 1.25)
        coefficients["a"] = _clamp(float(coefficients.get("a", 0.6)) * scale, 0.05, 1.5)
        coefficients["b"] = _clamp(float(coefficients.get("b", 0.55)) * scale, 0.05, 1.5)

    if interaction_key and interaction_key in coverage_result and not coverage_result[interaction_key].get("covered", True):
        target = float(coverage_result[interaction_key]["target"])
        lower = float(coverage_result[interaction_key]["ci_lower"])
        upper = float(coverage_result[interaction_key]["ci_upper"])
        midpoint = (lower + upper) / 2
        coefficients["interaction"] = _clamp(
            nudged(float(coefficients.get("interaction", 0.2)), target, midpoint, strength=0.9),
            -1.5,
            1.5,
        )

    return updated


def _clamp(value: float, lower: float, upper: float) -> float:
    return min(max(value, lower), upper)


def _build_lavaan_model(constructs: list[dict[str, Any]]) -> str:
    lines = []
    for construct in constructs:
        items = " + ".join(str(item) for item in construct["items"])
        lines.append(f"{construct['name']} =~ {items}")
    return "\n".join(lines)


def _field_hints_for_sem_payload(payload: dict[str, Any]) -> dict[str, str]:
    hints: dict[str, str] = {}
    for construct in payload.get("constructs", []):
        for item in construct.get("items", []):
            hints[str(item)] = "likert"
    for field in payload.get("observed_fields", []):
        name = field.get("name")
        field_type = field.get("type")
        if isinstance(name, str) and isinstance(field_type, str):
            hints[name] = field_type
    return hints


def _generate_exogenous_latents(
    rng: np.random.Generator,
    names: list[str],
    correlations: dict[str, Any],
    rows: int,
) -> dict[str, np.ndarray]:
    if not names:
        return {}
    covariance = np.eye(len(names))
    for left_index, left_name in enumerate(names):
        for right_index in range(left_index + 1, len(names)):
            right_name = names[right_index]
            value = _lookup_correlation(correlations, left_name, right_name)
            covariance[left_index, right_index] = value
            covariance[right_index, left_index] = value
    samples = rng.multivariate_normal(np.zeros(len(names)), covariance, size=rows)
    return {name: samples[:, index] for index, name in enumerate(names)}


def _lookup_correlation(correlations: dict[str, Any], left: str, right: str) -> float:
    if not isinstance(correlations, dict):
        return 0.2
    direct = correlations.get(f"{left}~~{right}")
    reverse = correlations.get(f"{right}~~{left}")
    value = direct if direct is not None else reverse
    return float(value) if value is not None else 0.2


def _discretize_likert(values: np.ndarray, scale_min: int, scale_max: int) -> np.ndarray:
    if scale_max <= scale_min:
        raise ValueError("scale.max must be greater than scale.min.")
    standardized = (values - np.mean(values)) / max(np.std(values), 1e-6)
    categories = scale_max - scale_min + 1
    thresholds = [NormalDist().inv_cdf(index / categories) for index in range(1, categories)]
    return np.digitize(standardized, thresholds) + scale_min


def _generate_observed_fields(
    observed_fields: list[dict[str, Any]],
    latent_scores: dict[str, np.ndarray],
    rng: np.random.Generator,
) -> dict[str, np.ndarray]:
    generated: dict[str, np.ndarray] = {}
    sample_size = len(next(iter(latent_scores.values()))) if latent_scores else 0
    for field in observed_fields:
        name = str(field["name"])
        field_type = str(field.get("type", "")).strip().lower()
        source_name = field.get("source")
        source_values = latent_scores.get(str(source_name)) if isinstance(source_name, str) else None
        if field_type in {"continuous", "float"}:
            coefficient = float(field.get("coefficient", 1.0))
            noise_sd = float(field.get("noise_sd", 0.8))
            base = source_values if source_values is not None else rng.normal(0.0, 1.0, sample_size)
            generated[name] = coefficient * base + rng.normal(0.0, noise_sd, sample_size)
        elif field_type in {"integer", "ordinal"}:
            scale_min = int(field.get("min", 1))
            scale_max = int(field.get("max", 5))
            base = source_values if source_values is not None else rng.normal(0.0, 1.0, sample_size)
            generated[name] = _discretize_likert(base, scale_min, scale_max)
        elif field_type == "boolean":
            probability = float(field.get("true_probability", 0.5))
            if source_values is not None:
                probability_vector = 1.0 / (1.0 + np.exp(-(source_values + math.log(probability / max(1.0 - probability, 1e-6)))))
            else:
                probability_vector = np.full(sample_size, probability)
            generated[name] = rng.binomial(1, np.clip(probability_vector, 0.001, 0.999), sample_size)
        elif field_type == "categorical":
            values = field.get("values", [])
            weights = field.get("weights")
            if not isinstance(values, list) or not values:
                raise ValueError(f"categorical observed field {name} requires values.")
            generated[name] = np.array(_sample_categorical(values, weights, sample_size, rng, source_values))
        else:
            raise ValueError(f"Unsupported observed field type: {field_type}")
    return generated


def _sample_categorical(
    values: list[Any],
    weights: Any,
    sample_size: int,
    rng: np.random.Generator,
    source_values: np.ndarray | None,
) -> list[Any]:
    if source_values is None:
        if weights is None:
            return [values[index] for index in rng.integers(0, len(values), size=sample_size)]
        normalized = np.array(weights, dtype=float)
        normalized = normalized / normalized.sum()
        indexes = rng.choice(len(values), size=sample_size, replace=True, p=normalized)
        return [values[int(index)] for index in indexes]

    quantiles = np.quantile(source_values, np.linspace(0.0, 1.0, len(values) + 1))
    sampled: list[Any] = []
    for value in source_values:
        index = 0
        while index + 1 < len(quantiles) and value > quantiles[index + 1]:
            index += 1
        sampled.append(values[min(index, len(values) - 1)])
    return sampled


def _pythonize(value: Any) -> Any:
    if isinstance(value, (np.integer,)):
        return int(value)
    if isinstance(value, (np.floating,)):
        return float(value)
    return value


def _write_csv(path: Path, rows: list[dict[str, Any]]) -> None:
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0].keys()))
        writer.writeheader()
        writer.writerows(rows)
