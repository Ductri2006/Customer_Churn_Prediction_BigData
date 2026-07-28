from __future__ import annotations

import csv
import json
import tempfile
import unittest
from pathlib import Path

import pandas as pd

from src.common.constants import PREDICTION_DETAIL_COLUMNS
from src.common.exceptions import ContractError
from src.module_b.training.train import train_model
from src.module_c.run import run_module_c


FIXTURE = Path(__file__).parents[1] / "fixtures" / "telco_small.csv"


class ModuleBToCIntegrationTest(unittest.TestCase):
    def setUp(self) -> None:
        self.temporary = tempfile.TemporaryDirectory()
        self.root = Path(self.temporary.name)
        self.model_dir = self.root / "model"
        self.manifest = train_model(
            FIXTURE,
            self.model_dir,
            training_run_id="train-integration",
            model_version="model-integration-v1",
        )

    def tearDown(self) -> None:
        self.temporary.cleanup()

    def test_end_to_end_outputs_reconcile(self) -> None:
        summary = run_module_c(
            FIXTURE,
            self.model_dir / "churn_pipeline.joblib",
            self.root / "runs",
            run_id="batch-integration",
            expected_model_version="model-integration-v1",
        )
        self.assertEqual(
            summary["totals"]["inputRows"],
            summary["totals"]["scoredRows"] + summary["totals"]["rejectedRows"],
        )
        self.assertEqual(
            summary["totals"]["scoredRows"],
            sum(summary["classificationCounts"].values()),
        )
        self.assertEqual(
            summary["totals"]["scoredRows"],
            sum(summary["riskCounts"].values()),
        )
        self.assertEqual(summary["threshold"], self.manifest["threshold"])

        details_path = (
            self.root
            / "runs"
            / "batch-integration"
            / "module-c"
            / "details"
            / "prediction_detail.csv"
        )
        with details_path.open("r", encoding="utf-8", newline="") as handle:
            reader = csv.DictReader(handle)
            self.assertEqual(reader.fieldnames, PREDICTION_DETAIL_COLUMNS)
            rows = list(reader)
        self.assertTrue(rows)
        self.assertTrue(
            all(row["modelVersion"] == "model-integration-v1" for row in rows)
        )
        self.assertTrue(all(row["runId"] == "batch-integration" for row in rows))

    def test_unlabelled_batch_and_bad_row(self) -> None:
        frame = pd.read_csv(FIXTURE).head(5).drop(columns=["Churn"])
        frame["MonthlyCharges"] = frame["MonthlyCharges"].astype("string")
        frame.loc[1, "MonthlyCharges"] = "not-a-number"
        batch_path = self.root / "unlabelled.csv"
        frame.to_csv(batch_path, index=False)

        summary = run_module_c(
            batch_path,
            self.model_dir / "churn_pipeline.joblib",
            self.root / "runs",
            run_id="batch-unlabelled",
        )
        self.assertEqual(summary["totals"]["inputRows"], 5)
        self.assertEqual(summary["totals"]["scoredRows"], 4)
        self.assertEqual(summary["totals"]["rejectedRows"], 1)

        summary_path = (
            self.root
            / "runs"
            / "batch-unlabelled"
            / "module-c"
            / "summary"
            / "prediction_summary.json"
        )
        persisted = json.loads(summary_path.read_text(encoding="utf-8"))
        self.assertEqual(persisted["status"], "SUCCESS")

    def test_missing_batch_column_fails_before_publish(self) -> None:
        frame = pd.read_csv(FIXTURE).head(3).drop(columns=["Contract"])
        batch_path = self.root / "missing-contract.csv"
        frame.to_csv(batch_path, index=False)

        with self.assertRaises(ContractError):
            run_module_c(
                batch_path,
                self.model_dir / "churn_pipeline.joblib",
                self.root / "runs",
                run_id="batch-bad-schema",
            )
        self.assertFalse((self.root / "runs" / "batch-bad-schema").exists())

    def test_duplicate_customer_is_rejected(self) -> None:
        frame = pd.read_csv(FIXTURE).head(3)
        duplicated = pd.concat([frame, frame.iloc[[0]]], ignore_index=True)
        batch_path = self.root / "duplicate.csv"
        duplicated.to_csv(batch_path, index=False)

        summary = run_module_c(
            batch_path,
            self.model_dir / "churn_pipeline.joblib",
            self.root / "runs",
            run_id="batch-duplicate",
        )
        self.assertEqual(summary["totals"]["inputRows"], 4)
        self.assertEqual(summary["totals"]["scoredRows"], 3)
        self.assertEqual(summary["totals"]["rejectedRows"], 1)


if __name__ == "__main__":
    unittest.main()
