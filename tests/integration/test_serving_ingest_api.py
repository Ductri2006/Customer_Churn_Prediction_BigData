from __future__ import annotations

import io
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from src.serving.app import create_app


class ServingIngestApiTest(unittest.TestCase):
    def test_ingest_endpoint_returns_synchronous_contract(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            app = create_app(
                repository=object(),
                config={"TESTING": True, "INGEST_OUTPUT_ROOT": temporary},
            )
            expected = {
                "ingestId": "ingest-web-1",
                "datasetVersion": "dataset-1",
                "labelMode": "UNLABELED",
                "status": "PREDICTED",
                "modelVersion": "model-v1",
                "predictionPath": "runs/ingest-web-1/module-c/details/prediction_detail.csv",
                "reportPath": "runs/ingest-web-1/module-d/reports/final_report.json",
                "candidateStatus": "NOT_APPLICABLE",
            }
            with patch("src.serving.app.ingest_csv", return_value=expected) as ingest:
                response = app.test_client().post(
                    "/api/ingest",
                    data={
                        "ingestId": "ingest-web-1",
                        "file": (io.BytesIO(b"customerID\nA\n"), "customers.csv"),
                    },
                    content_type="multipart/form-data",
                )
            self.assertEqual(response.status_code, 201)
            self.assertEqual(response.get_json(), expected)
            self.assertEqual(ingest.call_args.kwargs["ingest_id"], "ingest-web-1")
            self.assertEqual(ingest.call_args.args[1], Path(temporary).resolve())

    def test_ingest_requires_csv_and_ingest_id(self) -> None:
        app = create_app(repository=object(), config={"TESTING": True})
        missing = app.test_client().post("/api/ingest", data={})
        self.assertEqual(missing.status_code, 400)
        wrong = app.test_client().post(
            "/api/ingest",
            data={"ingestId": "x", "file": (io.BytesIO(b"x"), "bad.txt")},
            content_type="multipart/form-data",
        )
        self.assertEqual(wrong.status_code, 400)


if __name__ == "__main__":
    unittest.main()
