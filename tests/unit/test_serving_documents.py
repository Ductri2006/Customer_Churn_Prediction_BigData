from __future__ import annotations

import unittest

from src.serving.mongo_repository import (
    customer_document,
    report_document,
)


class ServingDocumentTest(unittest.TestCase):
    def test_customer_document_has_deterministic_idempotent_key(self) -> None:
        row = {"runId": "run-1", "customerID": "c-1", "prediction": "CHURN"}

        first = customer_document(row)
        second = customer_document(row)

        self.assertEqual(first["_id"], "run-1:c-1")
        self.assertEqual(first, second)

    def test_report_document_uses_run_id_as_key(self) -> None:
        report = {"runId": "run-1", "modelVersion": "model-v1", "status": "SUCCESS"}

        document = report_document(report)

        self.assertEqual(document["_id"], "run-1")
        self.assertEqual(document["runId"], "run-1")


if __name__ == "__main__":
    unittest.main()
