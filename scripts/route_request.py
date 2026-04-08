#!/usr/bin/env python3

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any


def route_request(payload: dict[str, Any]) -> dict[str, Any]:
    normalized = _normalize(payload)
    mode = _select_mode(normalized)
    missing = _missing_fields(normalized, mode)
    conflicts = _detect_conflicts(normalized, mode)
    return {
        "mode": mode,
        "recommended_backend_family": _recommended_backend(mode, normalized),
        "blocking_missing_fields": missing,
        "potential_conflicts": conflicts,
        "accepted_defaults": _defaults_applied(normalized, mode),
    }


def _normalize(payload: dict[str, Any]) -> dict[str, Any]:
    data = dict(payload)
    data.setdefault("request_text", "")
    data.setdefault("mode_hint", None)
    data.setdefault("rows", None)
    data.setdefault("fields", [])
    data.setdefault("constructs", [])
    data.setdefault("formula", None)
    data.setdefault("tests", [])
    data.setdefault("thresholds", {})
    data.setdefault("has_observed_data", False)
    data.setdefault("observed_data_path", None)
    return data


def _select_mode(payload: dict[str, Any]) -> str:
    hint = payload.get("mode_hint")
    if isinstance(hint, str) and hint in {"quick", "structured", "fit", "validate"}:
        return hint

    text = json.dumps(payload, ensure_ascii=True).lower()
    if any(token in text for token in ["cronbach_alpha", "omega", "htmt"]):
        return "validate"
    if any(token in text for token in ["bootstrap", "coverage", "mediation", "moderation", "sem", "cfa", "survey", "validity", "reliability"]):
        return "fit"
    if payload.get("has_observed_data") or payload.get("observed_data_path"):
        return "fit"
    if payload.get("fields"):
        return "structured"
    return "quick"


def _missing_fields(payload: dict[str, Any], mode: str) -> list[str]:
    missing: list[str] = []
    sem_backend = _recommended_backend(mode, payload) == "psychometrics_sem_workflow"
    if mode == "quick":
        if not payload.get("request_text"):
            missing.append("request_text")
        return missing

    if mode in {"structured", "fit"} and payload.get("rows") in (None, 0):
        missing.append("rows")

    if mode in {"structured", "fit"} and not payload.get("fields") and not sem_backend:
        missing.append("fields")

    if mode == "fit":
        if not (payload.get("has_observed_data") or payload.get("observed_data_path") or payload.get("constructs") or payload.get("formula")):
            missing.append("observed_data_or_model_spec")
        if not payload.get("tests"):
            missing.append("tests")
        if not payload.get("thresholds"):
            missing.append("thresholds")
        if sem_backend and not payload.get("constructs"):
            missing.append("constructs")
        if sem_backend and not payload.get("observed_data_path") and not payload.get("structural_model"):
            missing.append("structural_model")
        if sem_backend and "parameter_coverage" in {str(item).lower() for item in payload.get("tests", [])} and not payload.get("target_coefficients"):
            missing.append("target_coefficients")

    if mode == "validate":
        if not (payload.get("has_observed_data") or payload.get("observed_data_path")):
            missing.append("observed_data")
        if not payload.get("tests"):
            missing.append("tests")

    return missing


def _detect_conflicts(payload: dict[str, Any], mode: str) -> list[str]:
    conflicts: list[str] = []
    rows = payload.get("rows")
    tests = {str(item).lower() for item in payload.get("tests", [])}
    text = json.dumps(payload, ensure_ascii=True).lower()

    if mode == "fit" and rows and isinstance(rows, int) and rows < 200 and any(token in text for token in ["sem", "cfa", "mediation", "moderation"]):
        conflicts.append("sample_size_may_be_too_small_for_requested_sem_complexity")

    if "causal" in text and not any(token in text for token in ["identification", "instrument", "dag", "ignorability", "treatment"]):
        conflicts.append("causal_claim_requested_without_identification_assumptions")

    if ("coverage" in tests or "confidence_interval_width" in tests) and not payload.get("thresholds"):
        conflicts.append("interval_targets_requested_without_numeric_thresholds")

    return conflicts


def _recommended_backend(mode: str, payload: dict[str, Any]) -> str:
    text = json.dumps(payload, ensure_ascii=True).lower()
    if mode == "quick":
        return "local_random_utility"
    if mode == "structured":
        return "schema_generator"
    if any(
        token in text
        for token in [
            "sem",
            "mediation",
            "moderation",
            "cfa",
            "reliability",
            "validity",
            "cronbach_alpha",
            "indirect_effect",
            "interaction_significance",
            "confidence_interval_width",
            "parameter_coverage",
            "bootstrap_stability",
            "path_significance",
        ]
    ):
        return "psychometrics_sem_workflow"
    if mode == "validate" and any(token in text for token in ["cronbach_alpha", "cfa_fit", "reliability", "validity", "sem", "survey"]):
        return "psychometrics_sem_workflow"
    if mode == "validate" and (payload.get("has_observed_data") or payload.get("observed_data_path")):
        return "tabular_fit_workflow"
    if payload.get("has_observed_data") or payload.get("observed_data_path"):
        return "tabular_fit_workflow"
    return "simulation_workflow"


def _defaults_applied(payload: dict[str, Any], mode: str) -> list[str]:
    defaults: list[str] = []
    if mode != "quick" and not payload.get("output_format"):
        defaults.append("output_format=csv")
    return defaults


def main(argv: list[str]) -> int:
    if len(argv) != 2:
        print("Usage: route_request.py <spec.json>", file=sys.stderr)
        return 2
    path = Path(argv[1])
    payload = json.loads(path.read_text(encoding="utf-8"))
    print(json.dumps(route_request(payload), indent=2, ensure_ascii=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
