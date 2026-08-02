from __future__ import annotations

import csv
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock

from src.module_d.run import run_module_d
from src.storage.local_filesystem import LocalFilesystemStorage


PREDICTION_COLUMNS = [
    "runId",
    "modelVersion",
    "customerID",
    "probability",
    "prediction",
    "riskLevel",
    "actual",
    "Contract",
    "InternetService",
    "PaymentMethod",
    "tenure",
]


class ModuleDLocalIntegrationTest(unittest.TestCase):
    def test_d1_d2_d3_run_in_parallel_then_d4_publishes(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            prediction_csv = root / "prediction_detail.csv"
            rows = [
                {
                    "runId": "d-integration",
                    "modelVersion": "model-v1",
                    "customerID": "c1",
                    "probability": "0.9",
                    "prediction": "CHURN",
                    "riskLevel": "HIGH",
                    "actual": "Yes",
                    "Contract": "Month-to-month",
                    "InternetService": "DSL",
                    "PaymentMethod": "Electronic check",
                    "tenure": "12",
                },
                {
                    "runId": "d-integration",
                    "modelVersion": "model-v1",
                    "customerID": "c2",
                    "probability": "0.1",
                    "prediction": "STAY",
                    "riskLevel": "LOW",
                    "actual": "No",
                    "Contract": "One year",
                    "InternetService": "Fiber optic",
                    "PaymentMethod": "Mailed check",
                    "tenure": "49",
                },
            ]
            with prediction_csv.open("w", encoding="utf-8", newline="") as handle:
                writer = csv.DictWriter(handle, fieldnames=PREDICTION_COLUMNS)
                writer.writeheader()
                writer.writerows(rows)

            storage = LocalFilesystemStorage(root / "runs")
            storage.publish = Mock(wraps=storage.publish)

            summary = run_module_d(
                prediction_csv,
                root / "runs",
                run_id="d-integration",
                model_version="model-v1",
                storage=storage,
            )

            storage.publish.assert_called_once()

            module_root = root / "runs" / "d-integration" / "module-d"
            self.assertFalse((module_root / "stage").exists())
            self.assertEqual(summary["jobs"], {"D1": "SUCCESS", "D2": "SUCCESS", "D3": "SUCCESS", "D4": "SUCCESS"})
            self.assertEqual(summary["evaluation"]["evaluatedRows"], 2)
            self.assertTrue((module_root / "_SUCCESS").exists())
            self.assertTrue((module_root / "reports" / "final_report.json").exists())
            persisted = json.loads(
                (module_root / "reports" / "final_report.json").read_text(
                    encoding="utf-8"
                )
            )
            self.assertEqual(persisted["modelVersion"], "model-v1")


if __name__ == "__main__":
    unittest.main()
