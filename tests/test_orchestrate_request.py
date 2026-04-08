import json
import tempfile
import unittest
from pathlib import Path

from scripts.orchestrate_request import orchestrate


class OrchestrateRequestTests(unittest.TestCase):
    def test_quick_mode_completes(self) -> None:
        payload = {
            "name": "quick_case",
            "request_text": "Return 3 Bernoulli draws with p=0.7",
            "mode_hint": "quick",
            "seed": 5,
            "count": 3,
            "distribution": {"type": "bernoulli", "p": 0.7},
        }
        with tempfile.TemporaryDirectory() as temp_dir:
            result = orchestrate(payload, Path(temp_dir))
        self.assertEqual(result["status"], "completed")
        self.assertIn("report_path", result)

    def test_fit_mode_with_missing_fields_requests_input(self) -> None:
        payload = {
            "name": "fit_case",
            "request_text": "Generate SEM-ready survey data with bootstrap coverage.",
            "mode_hint": "fit",
            "rows": 200,
        }
        with tempfile.TemporaryDirectory() as temp_dir:
            result = orchestrate(payload, Path(temp_dir))
        self.assertEqual(result["status"], "needs_input")
        self.assertIn("blocking_missing_fields", result["routing"])

    def test_structured_mode_writes_output_and_report(self) -> None:
        payload = {
            "name": "structured_case",
            "mode_hint": "structured",
            "rows": 2,
            "output_format": "json",
            "seed": 3,
            "fields": [{"name": "id", "type": "sequence", "start": 10, "step": 1}],
        }
        with tempfile.TemporaryDirectory() as temp_dir:
            result = orchestrate(payload, Path(temp_dir))
            report_path = Path(result["report_path"])
            report = json.loads(report_path.read_text(encoding="utf-8"))
            self.assertEqual(result["status"], "completed")
            self.assertEqual(report["artifacts"]["output_path"].endswith(".json"), True)
            self.assertTrue(Path(report["artifacts"]["manifest_path"]).exists())

    def test_fit_tabular_mode_executes_backend(self) -> None:
        payload = {
            "name": "fit_tabular_case",
            "mode_hint": "fit",
            "rows": 3,
            "seed": 3,
            "fields": [{"name": "x", "type": "float"}],
            "observed_data_path": "assets/observed_demo.csv",
            "tests": ["mean_delta"],
            "thresholds": {"mean_delta": 1000},
        }
        with tempfile.TemporaryDirectory() as temp_dir:
            result = orchestrate(payload, Path(temp_dir))
        self.assertEqual(result["status"], "completed")
        self.assertEqual(result["result"]["backend_family"], "tabular_fit_workflow")

    def test_validate_sem_mode_executes_backend(self) -> None:
        payload = {
            "name": "validate_sem_case",
            "mode_hint": "validate",
            "observed_data_path": "assets/observed_survey.csv",
            "tests": ["cronbach_alpha"],
            "constructs": [
                {"name": "Satisfaction", "items": ["sat1", "sat2", "sat3"]},
            ],
        }
        with tempfile.TemporaryDirectory() as temp_dir:
            result = orchestrate(payload, Path(temp_dir))
        self.assertEqual(result["status"], "completed")
        self.assertEqual(result["result"]["backend_family"], "psychometrics_sem_workflow")

    def test_fit_sem_mode_generates_dataset(self) -> None:
        payload = {
            "name": "fit_sem_case",
            "mode_hint": "fit",
            "rows": 200,
            "seed": 11,
            "max_iterations": 2,
            "bootstrap_samples": 40,
            "constructs": [
                {"name": "Predictor", "items": ["x1", "x2", "x3"], "loadings": [0.84, 0.83, 0.82]},
                {"name": "Mediator", "items": ["m1", "m2", "m3"], "loadings": [0.85, 0.84, 0.83]},
                {"name": "Moderator", "items": ["w1", "w2", "w3"], "loadings": [0.83, 0.82, 0.81]},
                {"name": "Outcome", "items": ["y1", "y2", "y3"], "loadings": [0.86, 0.84, 0.82]},
            ],
            "observed_fields": [
                {"name": "region", "type": "categorical", "source": "Moderator", "values": ["east", "west"]},
                {"name": "tenure_band", "type": "ordinal", "source": "Predictor", "min": 1, "max": 4},
            ],
            "structural_model": {
                "predictor": "Predictor",
                "mediator": "Mediator",
                "moderator": "Moderator",
                "outcome": "Outcome",
                "coefficients": {"a": 0.7, "b": 0.6, "c_prime": 0.15, "w_main": 0.25, "interaction": 0.24},
            },
            "tests": [
                "cronbach_alpha",
                "cfa_fit",
                "path_significance",
                "indirect_effect",
                "interaction_significance",
            ],
            "thresholds": {
                "cronbach_alpha": 0.7,
                "cfa_fit": {"cfi_min": 0.85, "tli_min": 0.85, "rmsea_max": 0.1, "srmr_max": 0.1},
                "path_significance": {"default_max_p": 0.05, "Outcome~Predictor": 0.2},
                "indirect_effect": {"ci_excludes_zero": True},
                "interaction_significance": {"max_p": 0.1},
            },
        }
        with tempfile.TemporaryDirectory() as temp_dir:
            result = orchestrate(payload, Path(temp_dir))
            self.assertIn(result["status"], {"completed", "constraints_not_met"})
            self.assertEqual(result["result"]["backend_family"], "psychometrics_sem_workflow")
            self.assertTrue(Path(result["result"]["output_path"]).exists())
            self.assertTrue(Path(result["result"]["manifest_path"]).exists())
            manifest = json.loads(Path(result["result"]["manifest_path"]).read_text(encoding="utf-8"))
            self.assertIn("dataset_profile", manifest)
            self.assertIn("region", manifest["dataset_profile"]["fields"])
            self.assertEqual(manifest["dataset_profile"]["fields"]["tenure_band"]["kind"], "ordinal")


if __name__ == "__main__":
    unittest.main()
