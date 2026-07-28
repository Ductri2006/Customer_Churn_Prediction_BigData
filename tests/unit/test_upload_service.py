from __future__ import annotations

import csv
import io
import json
import tempfile
import unittest
from pathlib import Path

from src.serving.mongo_repository import InMemoryRepository
from src.serving.upload_service import UploadService


FIXTURE = Path(__file__).parents[1] / "fixtures" / "web_batch_partial.csv"


class FakePredictionService:
    metadata = {"modelVersion": "test-model"}

    def predict(self, row, *, source):
        if int(row["tenure"]) < 0:
            raise ValueError("tenure must be non-negative")
        return {
            "requestId": "request-" + row["customerID"],
            "customerID": row["customerID"],
            "source": source,
            "modelVersion": "test-model",
            "probability": 0.25,
            "prediction": "STAY",
            "riskLevel": "LOW",
        }


class UploadServiceTest(unittest.TestCase):
    def test_partial_upload_saves_valid_rows_and_rejected_csv(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            repository = InMemoryRepository()
            service = UploadService(
                prediction_service=FakePredictionService(),
                repository=repository,
                artifact_root=Path(directory),
                max_rows=10000,
            )
            result = service.process(FIXTURE, original_filename="customers.csv")

            self.assertEqual(result["status"], "PARTIAL_SUCCESS")
            self.assertEqual(result["totalRows"], 2)
            self.assertEqual(result["successRows"], 1)
            self.assertEqual(result["rejectedRows"], 1)
            self.assertTrue(Path(result["rejectedPath"]).is_file())
            self.assertIsNotNone(repository.get_upload_job(result["uploadId"]))
            with Path(result["rejectedPath"]).open(encoding="utf-8") as handle:
                rejected = list(csv.DictReader(handle))
            self.assertEqual(rejected[0]["rowNumber"], "3")
            self.assertEqual(rejected[0]["customerID"], "bad-001")
            self.assertIn("tenure", rejected[0]["errorReason"])
            self.assertEqual(json.loads(rejected[0]["rawRecord"])["customerID"], "bad-001")

    def test_missing_columns_are_rejected_before_prediction(self) -> None:
        class CountingPredictionService(FakePredictionService):
            calls = 0

            def predict(self, row, *, source):
                self.calls += 1
                return super().predict(row, source=source)

        prediction = CountingPredictionService()
        with tempfile.TemporaryDirectory() as directory:
            service = UploadService(prediction, InMemoryRepository(), Path(directory), max_rows=10)
            with self.assertRaises(ValueError):
                service.process(io.StringIO("customerID,gender\nx,Male\n"), original_filename="x.csv")
        self.assertEqual(prediction.calls, 0)


if __name__ == "__main__":
    unittest.main()
