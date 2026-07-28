from __future__ import annotations

from pathlib import Path
import unittest

from src.serving.import_reports import import_run
from src.serving.mongo_repository import InMemoryRepository


class ServingImportTest(unittest.TestCase):
    def test_import_run_adds_cleaned_prediction_and_report_documents(self) -> None:
        repository = InMemoryRepository()
        result = import_run(
            Path("tests/fixtures/serving_cleaned_small.csv"),
            Path("tests/fixtures/serving_prediction_small.csv"),
            Path("tests/fixtures/serving_report_small.json"),
            repository=repository,
        )

        self.assertEqual(result["cleanedCustomersUpserted"], 4)
        self.assertEqual(result["predictionsUpserted"], 4)
        self.assertEqual(result["reportsUpserted"], 1)
        self.assertEqual(repository.get_overview("run-1")["totalCustomers"], 4)
        rows = repository.search_serving_customers("run-1", {})
        self.assertEqual(len(rows), 4)
        self.assertTrue(all(row["runId"] == "run-1" for row in rows))
        self.assertTrue(all(row["importedAt"] for row in rows))


if __name__ == "__main__":
    unittest.main()
