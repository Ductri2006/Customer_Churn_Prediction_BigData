from __future__ import annotations

import unittest

from src.serving.mongo_repository import (
    clean_customer_document,
    customer_document,
    report_document,
    upload_job_document,
    web_prediction_document,
)


class ServingDocumentTest(unittest.TestCase):
    def test_customer_document_has_deterministic_idempotent_key(self) -> None:
        row = {"runId": "run-1", "customerID": "c-1", "prediction": "CHURN"}

        first = customer_document(row)
        second = customer_document(row)

        self.assertEqual(first["_id"], "run-1:c-1")
        self.assertEqual(first, second)

    def test_customer_document_does_not_allow_input_id_to_override_key(self) -> None:
        document = customer_document(
            {"_id": "evil", "runId": "run-1", "customerID": "c-1"}
        )
        self.assertEqual(document["_id"], "run-1:c-1")

    def test_report_document_uses_run_id_as_key(self) -> None:
        report = {"runId": "run-1", "modelVersion": "model-v1", "status": "SUCCESS"}

        document = report_document(report)

        self.assertEqual(document["_id"], "run-1")
        self.assertEqual(document["runId"], "run-1")

    def test_report_document_does_not_allow_input_id_to_override_key(self) -> None:
        document = report_document({"_id": "evil", "runId": "run-1"})
        self.assertEqual(document["_id"], "run-1")

    def test_clean_customer_document_has_stable_composite_key(self) -> None:
        document = clean_customer_document(
            {"runId": "run-1", "customerID": "c-1", "Churn": "Yes"}
        )
        self.assertEqual(document["_id"], "run-1:c-1")

    def test_clean_customer_document_does_not_allow_input_id_to_override_key(self) -> None:
        document = clean_customer_document(
            {"_id": "evil", "runId": "run-1", "customerID": "c-1"}
        )
        self.assertEqual(document["_id"], "run-1:c-1")

    def test_web_prediction_document_requires_request_id(self) -> None:
        document = web_prediction_document({"requestId": "request-1", "prediction": "CHURN"})
        self.assertEqual(document["_id"], "request-1")
        with self.assertRaises(ValueError):
            web_prediction_document({"prediction": "CHURN"})

    def test_web_prediction_document_does_not_allow_input_id_to_override_key(self) -> None:
        document = web_prediction_document({"_id": "evil", "requestId": "request-1"})
        self.assertEqual(document["_id"], "request-1")

    def test_upload_job_document_requires_upload_id(self) -> None:
        document = upload_job_document({"uploadId": "upload-1", "status": "READY"})
        self.assertEqual(document["_id"], "upload-1")
        with self.assertRaises(ValueError):
            upload_job_document({"status": "READY"})

    def test_upload_job_document_does_not_allow_input_id_to_override_key(self) -> None:
        document = upload_job_document({"_id": "evil", "uploadId": "upload-1"})
        self.assertEqual(document["_id"], "upload-1")


if __name__ == "__main__":
    unittest.main()
