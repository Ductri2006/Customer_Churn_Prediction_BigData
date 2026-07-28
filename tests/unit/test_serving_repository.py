from __future__ import annotations

import unittest

from src.serving.mongo_repository import InMemoryRepository, PyMongoRepository


class ServingRepositoryTest(unittest.TestCase):
    def setUp(self) -> None:
        self.repository = InMemoryRepository()
        self.repository.upsert_clean_customer(
            {"runId": "run-1", "customerID": "c-1", "Churn": "Yes"}
        )
        self.repository.upsert_clean_customer(
            {"runId": "run-1", "customerID": "c-2", "Churn": "No"}
        )
        self.repository.upsert_customer(
            {
                "runId": "run-1",
                "customerID": "c-1",
                "prediction": "CHURN",
                "riskLevel": "HIGH",
            }
        )

    def test_overview_uses_cleaned_total_and_batch_risk(self) -> None:
        overview = self.repository.get_overview("run-1")
        self.assertEqual(overview["totalCustomers"], 2)
        self.assertEqual(overview["actualChurned"], 1)
        self.assertEqual(overview["riskCounts"]["HIGH"], 1)

    def test_search_keeps_unscored_clean_customer(self) -> None:
        rows = self.repository.search_serving_customers("run-1", {})
        by_id = {row["customerID"]: row for row in rows}
        self.assertEqual(by_id["c-2"]["prediction"], "")

    def test_search_filters_clean_customer_by_churn(self) -> None:
        rows = self.repository.search_serving_customers("run-1", {"Churn": "Yes"})
        self.assertEqual([row["customerID"] for row in rows], ["c-1"])

    def test_web_prediction_does_not_change_batch_overview(self) -> None:
        self.repository.save_web_prediction(
            {
                "requestId": "request-1",
                "customerID": "c-2",
                "prediction": "CHURN",
                "riskLevel": "HIGH",
            }
        )
        overview = self.repository.get_overview("run-1")
        self.assertEqual(overview["scoredCustomers"], 1)

    def test_pymongo_search_escapes_literal_customer_query(self) -> None:
        class Cursor:
            def __iter__(self):
                return iter(())

            def sort(self, *_args):
                return self

            def limit(self, *_args):
                return self

        class Collection:
            def __init__(self):
                self.query = None

            def find(self, query, _projection):
                self.query = query
                return Cursor()

        repository = object.__new__(PyMongoRepository)
        collection = Collection()
        repository._customers = collection
        repository.search_customers("run-1", {"q": "c.1"})
        self.assertEqual(collection.query["customerID"]["$regex"], r"c\.1")

    def test_web_and_upload_documents_round_trip(self) -> None:
        prediction = {"requestId": "request-2", "customerID": "c-2", "prediction": "STAY"}
        upload = {"uploadId": "upload-1", "runId": "run-1", "status": "READY"}
        self.repository.save_web_prediction(prediction)
        self.repository.save_upload_job(upload)
        self.assertEqual(self.repository.get_web_prediction("request-2"), prediction)
        self.assertEqual(self.repository.get_upload_job("upload-1"), upload)

    def test_delete_web_predictions_by_upload_only_removes_matching_batch(self) -> None:
        for request_id, upload_id in (("request-a", "upload-a"), ("request-b", "upload-b")):
            self.repository.save_web_prediction(
                {"requestId": request_id, "customerID": request_id, "uploadId": upload_id}
            )

        self.repository.delete_web_predictions_by_upload("upload-a")

        self.assertIsNone(self.repository.get_web_prediction("request-a"))
        self.assertIsNotNone(self.repository.get_web_prediction("request-b"))

    def test_dashboard_combines_overview_and_report(self) -> None:
        self.repository.upsert_report(
            {"runId": "run-1", "status": "SUCCESS", "evaluation": {"accuracy": 0.8}}
        )
        self.assertEqual(
            self.repository.get_dashboard("run-1"),
            {
                "runId": "run-1",
                "overview": self.repository.get_overview("run-1"),
                "evaluation": {"accuracy": 0.8},
                "report": {
                    "runId": "run-1",
                    "status": "SUCCESS",
                    "evaluation": {"accuracy": 0.8},
                },
            },
        )


if __name__ == "__main__":
    unittest.main()
