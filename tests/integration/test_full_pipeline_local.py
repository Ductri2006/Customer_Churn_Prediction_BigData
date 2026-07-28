from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from src.module_a.run import run_module_a
from src.module_b.training.train import train_model
from src.module_c.run import run_module_c
from src.module_d.run import run_module_d


FIXTURE = Path(__file__).parents[1] / "fixtures" / "telco_small.csv"


class FullPipelineLocalTest(unittest.TestCase):
    def test_a_to_b_to_c_to_d_reconciles_all_contracts(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            runs = root / "runs"
            models = root / "models"
            run_id = "concept1-local"

            module_a = run_module_a(FIXTURE, runs, run_id=run_id)
            train_csv = runs / run_id / "module-a" / "train" / "train.csv"
            test_csv = runs / run_id / "module-a" / "test" / "test.csv"
            model_manifest = train_model(
                train_csv,
                models,
                training_run_id="training-local",
                model_version="model-local-v1",
            )
            module_c = run_module_c(
                test_csv,
                models / "churn_pipeline.joblib",
                runs,
                run_id=run_id,
                expected_model_version="model-local-v1",
            )
            detail_csv = runs / run_id / "module-c" / "details" / "prediction_detail.csv"
            module_d = run_module_d(
                detail_csv,
                runs,
                run_id=run_id,
                model_version="model-local-v1",
            )

            self.assertEqual(module_a["inputRows"], 40)
            self.assertEqual(module_a["validRows"], module_a["trainRows"] + module_a["testRows"])
            self.assertEqual(module_c["totals"]["scoredRows"] + module_c["totals"]["rejectedRows"], module_c["totals"]["inputRows"])
            self.assertEqual(module_d["runId"], run_id)
            self.assertEqual(module_d["modelVersion"], model_manifest["modelVersion"])
            self.assertTrue((runs / run_id / "module-a" / "_SUCCESS").exists())
            self.assertTrue((runs / run_id / "module-c" / "_SUCCESS").exists())
            self.assertTrue((runs / run_id / "module-d" / "_SUCCESS").exists())


if __name__ == "__main__":
    unittest.main()
