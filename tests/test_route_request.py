import json
import tempfile
import unittest
from pathlib import Path

from scripts.route_request import route_request


class RouteRequestTests(unittest.TestCase):
    def test_quick_mode_for_free_text(self) -> None:
        result = route_request({"request_text": "Give me a random boolean with p=0.7"})
        self.assertEqual(result["mode"], "quick")
        self.assertEqual(result["recommended_backend_family"], "local_random_utility")

    def test_structured_mode_requires_rows_and_fields(self) -> None:
        result = route_request({"fields": [{"name": "age", "type": "integer"}]})
        self.assertEqual(result["mode"], "structured")
        self.assertIn("rows", result["blocking_missing_fields"])

    def test_fit_mode_detects_sem_requirements(self) -> None:
        result = route_request(
            {
                "request_text": "Generate survey data with mediation, moderation, reliability and bootstrap coverage.",
                "rows": 200,
                "fields": [{"name": "x1", "type": "likert"}],
                "tests": ["coverage"],
                "thresholds": {"coverage": 0.95},
            }
        )
        self.assertEqual(result["mode"], "fit")
        self.assertEqual(result["recommended_backend_family"], "psychometrics_sem_workflow")

    def test_fit_sem_mode_requires_constructs_and_structural_model(self) -> None:
        result = route_request(
            {
                "mode_hint": "fit",
                "rows": 200,
                "fields": [{"name": "x1", "type": "likert"}],
                "tests": ["cronbach_alpha", "indirect_effect", "parameter_coverage"],
                "thresholds": {"cronbach_alpha": 0.7},
            }
        )
        self.assertIn("constructs", result["blocking_missing_fields"])
        self.assertIn("structural_model", result["blocking_missing_fields"])
        self.assertIn("target_coefficients", result["blocking_missing_fields"])

    def test_validate_mode_requires_observed_data(self) -> None:
        result = route_request({"mode_hint": "validate", "tests": ["cronbach_alpha"]})
        self.assertIn("observed_data", result["blocking_missing_fields"])

    def test_cli_usage_contract(self) -> None:
        payload = {"request_text": "Generate a random integer"}
        with tempfile.TemporaryDirectory() as temp_dir:
            path = Path(temp_dir) / "spec.json"
            path.write_text(json.dumps(payload), encoding="utf-8")
            result = route_request(json.loads(path.read_text(encoding="utf-8")))
        self.assertEqual(result["mode"], "quick")


if __name__ == "__main__":
    unittest.main()
