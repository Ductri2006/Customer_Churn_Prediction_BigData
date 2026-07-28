from __future__ import annotations

import unittest

from src.serving.app import create_app
from src.serving.mongo_repository import InMemoryRepository


class ServingApiTest(unittest.TestCase):
    def setUp(self) -> None:
        self.repository = InMemoryRepository()
        self.repository.upsert_report(
            {
                "runId": "run-1",
                "modelVersion": "model-v1",
                "status": "SUCCESS",
                "evaluation": {"metrics": {"accuracy": 0.8}},
            }
        )
        self.repository.upsert_customer(
            {
                "runId": "run-1",
                "customerID": "c-1",
                "prediction": "CHURN",
                "riskLevel": "HIGH",
            }
        )
        self.client = create_app(self.repository).test_client()

    def test_summary_endpoint_returns_json(self) -> None:
        response = self.client.get("/api/runs/run-1/summary")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.get_json()["runId"], "run-1")

    def test_customer_filters_and_csv_export(self) -> None:
        response = self.client.get("/api/runs/run-1/customers?riskLevel=HIGH")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.get_json()["items"][0]["customerID"], "c-1")

        csv_response = self.client.get("/api/runs/run-1/customers.csv")
        self.assertEqual(csv_response.status_code, 200)
        self.assertIn("customerID", csv_response.text)


if __name__ == "__main__":
    unittest.main()
