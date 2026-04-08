import tempfile
import unittest
from pathlib import Path
import json

from scripts.random_engine import build_rng
from scripts.tabular_backend import execute_tabular_fit, evaluate_tabular_dataset


class TabularBackendTests(unittest.TestCase):
    def test_execute_tabular_fit_writes_dataset_and_report(self) -> None:
        payload = {
            "name": "fit_case",
            "rows": 4,
            "seed": 17,
            "observed_data_path": "assets/observed_demo.csv",
            "tests": ["mean_delta", "category_distribution_l1"],
            "thresholds": {"mean_delta": 1000, "category_distribution_l1": 1.0},
        }
        with tempfile.TemporaryDirectory() as temp_dir:
            workspace = Path(temp_dir)
            result = execute_tabular_fit(payload, build_rng(17), workspace / "outputs", workspace / "reports")
            self.assertEqual(result["backend_family"], "tabular_fit_workflow")
            self.assertTrue(Path(result["output_path"]).exists())
            self.assertTrue(Path(result["evaluation_report_path"]).exists())
            self.assertTrue(Path(result["manifest_path"]).exists())
            manifest = json.loads(Path(result["manifest_path"]).read_text(encoding="utf-8"))
            self.assertIn("dataset_profile", manifest)
            self.assertIn("fields", manifest["dataset_profile"])

    def test_evaluate_tabular_dataset_returns_requested_metrics(self) -> None:
        observed = [
            {"x": "1", "group": "A"},
            {"x": "2", "group": "B"},
        ]
        candidate = [
            {"x": 1.5, "group": "A"},
            {"x": 1.8, "group": "A"},
        ]
        result = evaluate_tabular_dataset(
            observed_rows=observed,
            candidate_rows=candidate,
            tests=["mean_delta", "category_distribution_l1", "ks_statistic"],
            thresholds={"mean_delta": 1.0, "category_distribution_l1": 1.0, "ks_statistic": 1.0},
        )
        self.assertIn("x", result["metrics"])
        self.assertIn("group", result["metrics"])
        self.assertIn("mean_delta", result["metrics"]["x"])
        self.assertIn("category_distribution_l1", result["metrics"]["group"])
