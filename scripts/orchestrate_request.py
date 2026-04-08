#!/usr/bin/env python3

from __future__ import annotations

import json
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

try:
    from scripts.sem_backend import execute_sem_fit, execute_sem_validate
    from scripts.random_engine import build_rng, execute_quick, execute_structured
    from scripts.reporting import build_dataset_profile, build_generation_manifest, write_manifest
    from scripts.route_request import route_request
    from scripts.tabular_backend import execute_tabular_fit, execute_tabular_validate
except ModuleNotFoundError:
    from sem_backend import execute_sem_fit, execute_sem_validate
    from random_engine import build_rng, execute_quick, execute_structured
    from reporting import build_dataset_profile, build_generation_manifest, write_manifest
    from route_request import route_request
    from tabular_backend import execute_tabular_fit, execute_tabular_validate


UTC = timezone.utc


def orchestrate(payload: dict[str, Any], workspace: Path) -> dict[str, Any]:
    routing = route_request(payload)
    run_id = payload.get("name") or f"run_{datetime.now(UTC).strftime('%Y%m%dT%H%M%SZ')}"
    base_report = {
        "run_id": run_id,
        "mode": routing["mode"],
        "routing": routing,
        "request": payload,
        "status": "planned",
    }

    if routing["blocking_missing_fields"]:
        base_report["status"] = "needs_input"
        return base_report

    if routing["potential_conflicts"]:
        base_report["status"] = "conflict"
        return base_report

    rng = build_rng(_coerce_seed(payload.get("seed")))
    outputs_dir = workspace / "outputs"
    reports_dir = workspace / "reports"
    outputs_dir.mkdir(parents=True, exist_ok=True)
    reports_dir.mkdir(parents=True, exist_ok=True)

    mode = routing["mode"]
    if mode == "quick":
        result = execute_quick(payload, rng)
        base_report["status"] = "completed"
        base_report["result"] = result
        manifest_path = reports_dir / f"{run_id}.manifest.json"
        manifest = build_generation_manifest(
            payload=payload,
            backend_family="local_random_utility",
            output_path="inline_values",
            dataset_profile=build_dataset_profile([{"value": value} for value in result["values"]], {"value": "numeric"}),
            generation_parameters={"distribution": payload.get("distribution"), "count": payload.get("count", 1)},
        )
        write_manifest(manifest_path, manifest)
        base_report["artifacts"] = {"manifest_path": str(manifest_path)}
    elif mode == "structured":
        result, artifacts = execute_structured(payload, rng, outputs_dir, reports_dir)
        base_report["status"] = "completed"
        base_report["result"] = result
        base_report["artifacts"] = {
            "output_path": str(artifacts.output_path) if artifacts.output_path else None,
            "manifest_path": result.get("manifest_path"),
        }
    elif mode == "fit" and routing["recommended_backend_family"] == "tabular_fit_workflow":
        result = execute_tabular_fit(payload, rng, outputs_dir, reports_dir)
        base_report["status"] = "completed"
        base_report["result"] = result
        base_report["artifacts"] = {
            "output_path": result["output_path"],
            "evaluation_report_path": result["evaluation_report_path"],
            "manifest_path": result.get("manifest_path"),
        }
    elif mode == "fit" and routing["recommended_backend_family"] == "psychometrics_sem_workflow":
        result = execute_sem_fit(payload, rng, outputs_dir, reports_dir)
        base_report["status"] = "completed" if result["status"] == "completed" else "constraints_not_met"
        base_report["result"] = result
        base_report["artifacts"] = {
            "output_path": result["output_path"],
            "report_path": result["report_path"],
            "manifest_path": result.get("manifest_path"),
        }
    elif mode == "validate" and routing["recommended_backend_family"] == "tabular_fit_workflow":
        result = execute_tabular_validate(payload, reports_dir)
        base_report["status"] = "completed"
        base_report["result"] = result
        base_report["artifacts"] = {
            "report_path": result["report_path"],
        }
    elif mode == "validate" and routing["recommended_backend_family"] == "psychometrics_sem_workflow":
        result = execute_sem_validate(payload, reports_dir)
        base_report["status"] = "completed"
        base_report["result"] = result
        base_report["artifacts"] = {
            "report_path": result["report_path"],
        }
    else:
        base_report["status"] = "planned_backend_execution"
        base_report["plan"] = _build_backend_plan(mode, routing["recommended_backend_family"])

    report_path = reports_dir / f"{run_id}.json"
    report_path.write_text(json.dumps(base_report, indent=2, ensure_ascii=True), encoding="utf-8")
    base_report["report_path"] = str(report_path)
    return base_report


def _build_backend_plan(mode: str, backend: str) -> dict[str, Any]:
    if mode == "fit":
        return {
            "backend_family": backend,
            "execution_state": "not_implemented",
            "next_actions": [
                "collect blocking statistical requirements",
                "select fit backend",
                "run generation and validation loop",
            ],
        }
    if mode == "validate":
        return {
            "backend_family": backend,
            "execution_state": "not_implemented",
            "next_actions": [
                "load observed dataset",
                "run requested validation suite",
                "summarize pass/fail and limitations",
            ],
        }
    return {"backend_family": backend, "execution_state": "not_implemented"}


def _coerce_seed(raw: Any) -> int | None:
    if raw is None:
        return None
    return int(raw)


def main(argv: list[str]) -> int:
    if len(argv) != 2:
        print("Usage: orchestrate_request.py <spec.json>", file=sys.stderr)
        return 2
    spec_path = Path(argv[1])
    payload = json.loads(spec_path.read_text(encoding="utf-8"))
    result = orchestrate(payload, spec_path.resolve().parents[1])
    print(json.dumps(result, indent=2, ensure_ascii=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
