from __future__ import annotations

import io
import tempfile
import unittest
from pathlib import Path

from src.serving.app import create_app
from src.serving.mongo_repository import InMemoryRepository


FIXTURE = Path(__file__).parents[1] / "fixtures" / "web_batch_partial.csv"


class FakePredictionService:
    metadata = {"modelVersion": "test-model"}

    def predict(self, row, *, source):
        if int(row["tenure"]) < 0:
            raise ValueError("tenure must be non-negative")
        return {
            "requestId": "req-" + row["customerID"],
            "customerID": row["customerID"],
            "source": source,
            "modelVersion": "test-model",
        }


class ServingUploadApiTest(unittest.TestCase):
    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory()
        self.repository = InMemoryRepository()
        self.client = create_app(
            repository=self.repository,
            prediction_service=FakePredictionService(),
            config={"TESTING": True, "WEB_ARTIFACT_ROOT": self.temp.name},
        ).test_client()

    def tearDown(self) -> None:
        self.temp.cleanup()

    def test_csv_upload_returns_job_summary_and_rejected_download(self) -> None:
        with FIXTURE.open("rb") as handle:
            response = self.client.post(
                "/api/upload",
                data={"file": (handle, "customers.csv")},
                content_type="multipart/form-data",
            )
        self.assertEqual(response.status_code, 201)
        payload = response.get_json()
        self.assertEqual(payload["status"], "PARTIAL_SUCCESS")
        self.assertEqual(payload["successRows"], 1)
        self.assertEqual(payload["rejectedRows"], 1)
        self.assertNotIn("rejectedPath", payload)
        rejected = self.client.get(payload["rejectedUrl"])
        self.assertEqual(rejected.status_code, 200)
        self.assertIn("bad-001", rejected.text)
        rejected.close()

    def test_non_csv_upload_is_rejected(self) -> None:
        response = self.client.post(
            "/api/upload",
            data={"file": (io.BytesIO(b"text"), "customers.txt")},
            content_type="multipart/form-data",
        )
        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.get_json()["error"]["code"], "INVALID_FILE")


if __name__ == "__main__":
    unittest.main()
