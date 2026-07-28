from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from src.concept1 import run_concept1_local


FIXTURE = Path(__file__).parents[1] / "fixtures" / "telco_small.csv"


class Concept1RunnerTest(unittest.TestCase):
    def test_one_function_runs_all_four_modules(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            result = run_concept1_local(
                FIXTURE,
                Path(temporary),
                run_id="one-command",
                training_run_id="one-command-training",
                model_version="one-command-model-v1",
            )

            self.assertEqual(result["status"], "SUCCESS")
            self.assertEqual(result["modules"], {"A": "SUCCESS", "B": "SUCCESS", "C": "SUCCESS", "D": "SUCCESS"})
            self.assertTrue(Path(result["finalReport"]).exists())


if __name__ == "__main__":
    unittest.main()
