import unittest

from scripts.sem_backend import _calibrate_structural_model, evaluate_sem_result, find_rscript


class SemBackendTests(unittest.TestCase):
    def test_find_rscript_returns_path_when_installed(self) -> None:
        self.assertIsNotNone(find_rscript())

    def test_evaluate_sem_result_applies_thresholds(self) -> None:
        result = {
            "cronbach_alpha": {"A": 0.81},
            "cfa_fit": {"cfi": 0.93, "tli": 0.92, "rmsea": 0.05, "srmr": 0.04},
            "indirect_effect": {"ci_excludes_zero": True},
        }
        evaluation = evaluate_sem_result(
            result=result,
            thresholds={
                "cronbach_alpha": 0.7,
                "cfa_fit": {"cfi_min": 0.9, "tli_min": 0.9, "rmsea_max": 0.08, "srmr_max": 0.08},
                "indirect_effect": {"ci_excludes_zero": True},
            },
            tests=["cronbach_alpha", "cfa_fit", "indirect_effect"],
        )
        self.assertTrue(evaluation["all_passed"])

    def test_calibration_moves_coefficients_toward_targets(self) -> None:
        structural_model = {
            "predictor": "Predictor",
            "mediator": "Mediator",
            "moderator": "Moderator",
            "outcome": "Outcome",
            "coefficients": {"a": 0.66, "b": 0.52, "interaction": 0.2},
        }
        validation_result = {
            "path_significance": {
                "Mediator~Predictor": {"estimate": 0.62},
                "Outcome~Predictor:Moderator": {"estimate": 0.11},
            },
            "indirect_effect": {"estimate": 0.29},
            "parameter_coverage": {
                "indirect_effect": {"target": 0.14, "ci_lower": 0.23, "ci_upper": 0.38, "covered": False},
                "Outcome~Predictor:Moderator": {"target": 0.18, "ci_lower": 0.06, "ci_upper": 0.15, "covered": False},
            },
        }
        evaluation = {"details": {"path_significance": {"passed": True}, "interaction_significance": {"passed": True}}}
        updated = _calibrate_structural_model(
            structural_model=structural_model,
            validation_result=validation_result,
            target_coefficients={"Mediator~Predictor": 0.58, "indirect_effect": 0.14, "Outcome~Predictor:Moderator": 0.18},
            evaluation=evaluation,
        )
        self.assertLess(updated["coefficients"]["a"], structural_model["coefficients"]["a"])
        self.assertGreater(updated["coefficients"]["interaction"], structural_model["coefficients"]["interaction"])


if __name__ == "__main__":
    unittest.main()
