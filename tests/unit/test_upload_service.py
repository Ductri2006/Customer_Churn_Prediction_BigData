from __future__ import annotations

import csv
import io
import json
import tempfile
import unittest
from pathlib import Path

from src.serving.mongo_repository import InMemoryRepository
from src.serving.prediction_service import PredictionValidationError
from src.serving.upload_service import (
    UploadInvalidCsvError,
    UploadProcessingError,
    UploadService,
    UploadTooManyRowsError,
)


FIXTURE = Path(__file__).parents[1] / "fixtures" / "web_batch_partial.csv"


class FakePredictionService:
    metadata = {"modelVersion": "test-model"}

    def predict(self, row, *, source):
        if int(row["tenure"]) < 0:
            raise PredictionValidationError({"tenure": "must be non-negative"})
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
            with self.assertRaises(UploadInvalidCsvError):
                service.process(io.StringIO("customerID,gender\nx,Male\n"), original_filename="x.csv")
        self.assertEqual(prediction.calls, 0)

    def test_row_limit_stops_at_max_plus_one_before_inference(self) -> None:
        header = FIXTURE.read_text(encoding="utf-8").splitlines()[0]
        valid = FIXTURE.read_text(encoding="utf-8").splitlines()[1]

        class GuardedCsv(io.StringIO):
            reads = 0

            def __next__(self):
                self.reads += 1
                if self.reads > 4:  # header + max_rows + one overflow row
                    raise AssertionError("reader consumed beyond max_rows + 1")
                return super().__next__()

        class CountingPredictionService(FakePredictionService):
            calls = 0

            def predict(self, row, *, source):
                self.calls += 1
                return super().predict(row, source=source)

        source = GuardedCsv("\n".join([header, valid, valid, valid, valid, valid]) + "\n")
        prediction = CountingPredictionService()
        with tempfile.TemporaryDirectory() as directory:
            service = UploadService(prediction, InMemoryRepository(), Path(directory), max_rows=2)
            with self.assertRaises(UploadTooManyRowsError):
                service.process(source, original_filename="large.csv")
        self.assertEqual(source.reads, 4)
        self.assertEqual(prediction.calls, 0)

    def test_inference_failure_updates_processing_job_to_failed(self) -> None:
        class BrokenPredictionService(FakePredictionService):
            def predict(self, row, *, source):
                raise RuntimeError("model backend unavailable")

        class TrackingRepository(InMemoryRepository):
            jobs = []

            def save_upload_job(self, row):
                self.jobs.append(dict(row))
                return super().save_upload_job(row)

        repository = TrackingRepository()
        with tempfile.TemporaryDirectory() as directory:
            service = UploadService(BrokenPredictionService(), repository, Path(directory), max_rows=10)
            with self.assertRaises(UploadProcessingError) as raised:
                service.process(FIXTURE, original_filename="customers.csv")

        self.assertEqual(raised.exception.upload_id, repository.jobs[0]["uploadId"])
        self.assertEqual(repository.jobs[0]["status"], "PROCESSING")
        self.assertEqual(repository.jobs[0]["successRows"], 0)
        self.assertEqual(repository.jobs[-1]["status"], "FAILED")
        self.assertIn("model backend unavailable", repository.jobs[-1]["error"])

    def test_mid_save_failure_removes_predictions_and_saves_failed_job(self) -> None:
        class BrokenRepository(InMemoryRepository):
            prediction_calls = 0
            latest_upload_id = ""

            def save_web_prediction(self, row):
                self.prediction_calls += 1
                if self.prediction_calls == 2:
                    raise RuntimeError("database unavailable")
                return super().save_web_prediction(row)

            def save_upload_job(self, row):
                self.latest_upload_id = row["uploadId"]
                return super().save_upload_job(row)

        repository = BrokenRepository()
        content = FIXTURE.read_text(encoding="utf-8").replace("bad-001,Male,0,No,No,-1", "bad-001,Male,0,No,No,1")
        with tempfile.TemporaryDirectory() as directory:
            service = UploadService(FakePredictionService(), repository, Path(directory), max_rows=10)
            with self.assertRaisesRegex(RuntimeError, "database unavailable"):
                service.process(io.StringIO(content), original_filename="customers.csv")

        self.assertIsNone(repository.get_web_prediction("request-valid-001"))
        self.assertIsNone(repository.get_web_prediction("request-bad-001"))
        failed = repository.get_upload_job(repository.latest_upload_id)
        self.assertEqual(failed["status"], "FAILED")
        self.assertEqual(failed["totalRows"], 2)
        self.assertEqual(failed["successRows"], 2)
        self.assertIn("database unavailable", failed["error"])

    def test_cleanup_failure_records_cleanup_required(self) -> None:
        class BrokenRepository(InMemoryRepository):
            prediction_calls = 0
            latest_upload_id = ""

            def save_web_prediction(self, row):
                self.prediction_calls += 1
                if self.prediction_calls == 2:
                    raise RuntimeError("database unavailable")
                return super().save_web_prediction(row)

            def delete_web_predictions_by_upload(self, upload_id):
                raise RuntimeError("cleanup unavailable")

            def save_upload_job(self, row):
                self.latest_upload_id = row["uploadId"]
                return super().save_upload_job(row)

        repository = BrokenRepository()
        content = FIXTURE.read_text(encoding="utf-8").replace("bad-001,Male,0,No,No,-1", "bad-001,Male,0,No,No,1")
        with tempfile.TemporaryDirectory() as directory:
            service = UploadService(FakePredictionService(), repository, Path(directory), max_rows=10)
            with self.assertRaises(UploadProcessingError) as raised:
                service.process(io.StringIO(content), original_filename="customers.csv")

        self.assertTrue(raised.exception.cleanup_required)
        failed = repository.get_upload_job(repository.latest_upload_id)
        self.assertTrue(failed["cleanupRequired"])
        self.assertIn("cleanup unavailable", failed["cleanupError"])


if __name__ == "__main__":
    unittest.main()
