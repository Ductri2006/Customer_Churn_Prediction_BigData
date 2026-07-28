from __future__ import annotations

import unittest
from unittest.mock import patch
from urllib.parse import quote

from src.serving.app import create_app
from src.serving.mongo_repository import InMemoryRepository


class ServingAnalyticsApiTest(unittest.TestCase):
    def setUp(self) -> None:
        self.repository = InMemoryRepository()
        self.repository.upsert_clean_customer(
            {
                "runId": "run-1",
                "customerID": "c-1",
                "Churn": "Yes",
                "Contract": "Month-to-month",
            }
        )
        self.repository.upsert_clean_customer(
            {
                "runId": "run-1",
                "customerID": "c-2",
                "Churn": "No",
                "Contract": "Two year",
            }
        )
        self.repository.upsert_customer(
            {
                "runId": "run-1",
                "customerID": "c-1",
                "prediction": "CHURN",
                "riskLevel": "HIGH",
                "InternetService": "Fiber optic",
                "PaymentMethod": "Electronic check",
            }
        )
        self.repository.upsert_report(
            {
                "runId": "run-1",
                "status": "SUCCESS",
                "evaluation": {"metrics": {"accuracy": 0.8}},
            }
        )
        self.client = create_app(self.repository).test_client()

    def test_overview_returns_real_customer_and_risk_counts(self) -> None:
        response = self.client.get("/api/overview?runId=run-1")

        payload = response.get_json()
        self.assertEqual(response.status_code, 200)
        self.assertEqual(payload["totalCustomers"], 2)
        self.assertEqual(payload["actualChurned"], 1)
        self.assertEqual(payload["riskCounts"]["HIGH"], 1)

    def test_dashboard_combines_overview_and_final_report(self) -> None:
        response = self.client.get("/api/dashboard?runId=run-1")

        payload = response.get_json()
        self.assertEqual(response.status_code, 200)
        self.assertEqual(payload["runId"], "run-1")
        self.assertIn("evaluation", payload)
        self.assertIn("overview", payload)

    def test_search_keeps_customer_without_prediction(self) -> None:
        response = self.client.get("/api/search?runId=run-1&q=c-2")

        item = response.get_json()["items"][0]
        self.assertEqual(response.status_code, 200)
        self.assertEqual(item["customerID"], "c-2")
        self.assertEqual(item["prediction"], "")

    def test_search_passes_all_filters_including_churn(self) -> None:
        response = self.client.get(
            "/api/search?runId=run-1&Contract=Month-to-month&InternetService=Fiber%20optic"
            "&PaymentMethod=Electronic%20check&Churn=Yes&prediction=CHURN&riskLevel=HIGH"
        )

        payload = response.get_json()
        self.assertEqual(response.status_code, 200)
        self.assertEqual([item["customerID"] for item in payload["items"]], ["c-1"])

    def test_search_csv_matches_combined_search_filters_and_unscored_rows(self) -> None:
        response = self.client.get("/api/search.csv?runId=run-1&Churn=No")

        self.assertEqual(response.status_code, 200)
        self.assertIn("customerID,Churn,prediction,riskLevel", response.text.splitlines()[0])
        self.assertIn("c-2,No,,,Two year", response.text)
        self.assertNotIn("c-1,Yes", response.text)

    def test_search_csv_escapes_formula_cells(self) -> None:
        self.repository.upsert_clean_customer(
            {
                "runId": "run-1",
                "customerID": "=2+2",
                "Churn": "No",
                "Contract": "Two year",
            }
        )

        response = self.client.get("/api/search.csv?runId=run-1&q=%3D2%2B2")

        self.assertEqual(response.status_code, 200)
        self.assertIn("'=2+2", response.text)
        self.assertNotIn("\n=2+2", response.text)

    def test_legacy_csv_filename_rejects_raw_run_id(self) -> None:
        malicious = 'evil"\r\nX-Header: injected'
        response = self.client.get("/api/runs/" + quote(malicious, safe="") + "/customers.csv")

        self.assertEqual(response.status_code, 200)
        disposition = response.headers["Content-Disposition"]
        self.assertNotIn(malicious, disposition)
        self.assertNotIn("\r", disposition)
        self.assertNotIn("\n", disposition)
        self.assertIn("customers.csv", disposition)

    def test_legacy_customer_search_ignores_churn_filter(self) -> None:
        response = self.client.get("/api/runs/run-1/customers?Churn=Yes")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            [item["customerID"] for item in response.get_json()["items"]], ["c-1"]
        )

    def test_omitted_run_id_uses_first_report(self) -> None:
        response = self.client.get("/api/overview")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.get_json()["runId"], "run-1")

    def test_missing_explicit_run_id_returns_run_not_found(self) -> None:
        response = self.client.get("/api/dashboard?runId=missing")

        self.assertEqual(response.status_code, 404)
        self.assertEqual(response.get_json()["error"]["code"], "RUN_NOT_FOUND")

    def test_no_runs_returns_empty_analytics(self) -> None:
        client = create_app(InMemoryRepository()).test_client()

        overview = client.get("/api/overview")
        search = client.get("/api/search")

        self.assertEqual(overview.status_code, 200)
        self.assertEqual(overview.get_json()["totalCustomers"], 0)
        self.assertEqual(search.status_code, 200)
        self.assertEqual(search.get_json()["items"], [])

    def test_analytics_returns_service_unavailable_without_repository(self) -> None:
        with patch(
            "src.serving.app.PyMongoRepository", side_effect=RuntimeError("offline")
        ):
            client = create_app(repository=None).test_client()

        response = client.get("/api/overview?runId=run-1")

        self.assertEqual(response.status_code, 503)
        self.assertEqual(response.get_json()["error"]["code"], "SERVICE_UNAVAILABLE")


if __name__ == "__main__":
    unittest.main()
