import csv
import tempfile
import unittest
from pathlib import Path

from scripts.random_engine import build_rng, execute_quick, execute_structured


class RandomEngineTests(unittest.TestCase):
    def test_execute_quick_bernoulli_is_reproducible(self) -> None:
        payload = {
            "seed": 5,
            "count": 4,
            "distribution": {"type": "bernoulli", "p": 0.7},
        }
        result = execute_quick(payload, build_rng(5))
        self.assertEqual(result["count"], 4)
        self.assertEqual(result["values"], [True, False, False, False])

    def test_execute_structured_writes_csv(self) -> None:
        payload = {
            "name": "demo",
            "rows": 3,
            "output_format": "csv",
            "seed": 9,
            "fields": [
                {"name": "id", "type": "sequence", "start": 1, "step": 1},
                {"name": "score", "type": "likert", "min": 1, "max": 5},
            ],
        }
        with tempfile.TemporaryDirectory() as temp_dir:
            report, artifacts = execute_structured(payload, build_rng(9), Path(temp_dir))
            self.assertEqual(report["rows"], 3)
            self.assertIsNotNone(artifacts.output_path)
            with artifacts.output_path.open("r", encoding="utf-8") as handle:
                rows = list(csv.DictReader(handle))
        self.assertEqual(len(rows), 3)
        self.assertEqual(rows[0]["id"], "1")


if __name__ == "__main__":
    unittest.main()
