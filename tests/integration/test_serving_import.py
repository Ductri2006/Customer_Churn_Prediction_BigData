from __future__ import annotations

import csv
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from src.serving.import_reports import import_run
from src.serving.mongo_repository import InMemoryRepository


FIXTURES = Path(__file__).resolve().parents[1] / "fixtures"


class ServingImportTest(unittest.TestCase):
    def test_import_run_adds_cleaned_prediction_and_report_documents(self) -> None:
        repository = InMemoryRepository()
        result = import_run(
            FIXTURES / "serving_cleaned_small.csv",
            FIXTURES / "serving_prediction_small.csv",
            FIXTURES / "serving_report_small.json",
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

    def test_mismatched_prediction_run_is_rejected_without_writes(self) -> None:
        with TemporaryDirectory() as temp_dir:
            prediction_path = Path(temp_dir) / "prediction.csv"
            prediction_text = (FIXTURES / "serving_prediction_small.csv").read_text(
                encoding="utf-8"
            )
            prediction_path.write_text(
                prediction_text.replace(
                    "run-1,model-v1,2026-07-28T00:00:00Z,serving.csv,c-004",
                    "run-2,model-v1,2026-07-28T00:00:00Z,serving.csv,c-004",
                ),
                encoding="utf-8",
            )
            repository = InMemoryRepository()

            with self.assertRaisesRegex(ValueError, "Prediction.*runId"):
                import_run(
                    FIXTURES / "serving_cleaned_small.csv",
                    prediction_path,
                    FIXTURES / "serving_report_small.json",
                    repository=repository,
                )

        self._assert_repository_empty(repository)

    def test_mismatched_cleaned_run_is_rejected_without_writes(self) -> None:
        with TemporaryDirectory() as temp_dir:
            cleaned_path = Path(temp_dir) / "cleaned.csv"
            with (FIXTURES / "serving_cleaned_small.csv").open(
                "r", encoding="utf-8", newline=""
            ) as source:
                rows = list(csv.DictReader(source))
            rows[-1]["runId"] = "run-2"
            with cleaned_path.open("w", encoding="utf-8", newline="") as target:
                writer = csv.DictWriter(target, fieldnames=[*rows[0], "runId"])
                writer.writeheader()
                writer.writerows(rows)
            repository = InMemoryRepository()

            with self.assertRaisesRegex(ValueError, "Cleaned.*runId"):
                import_run(
                    cleaned_path,
                    FIXTURES / "serving_prediction_small.csv",
                    FIXTURES / "serving_report_small.json",
                    repository=repository,
                )

        self._assert_repository_empty(repository)

    def test_malformed_csv_headers_are_rejected_without_writes(self) -> None:
        cases = {
            "cleaned": ("customerID,Churn\nc-1,Yes\n", None),
            "prediction": (None, "runId,customerID,riskLevel\nrun-1,c-1,HIGH\n"),
        }
        for name, (cleaned_text, prediction_text) in cases.items():
            with self.subTest(name=name), TemporaryDirectory() as temp_dir:
                cleaned_path = FIXTURES / "serving_cleaned_small.csv"
                prediction_path = FIXTURES / "serving_prediction_small.csv"
                if cleaned_text is not None:
                    cleaned_path = Path(temp_dir) / "cleaned.csv"
                    cleaned_path.write_text(cleaned_text, encoding="utf-8")
                if prediction_text is not None:
                    prediction_path = Path(temp_dir) / "prediction.csv"
                    prediction_path.write_text(prediction_text, encoding="utf-8")
                repository = InMemoryRepository()

                with self.assertRaisesRegex(ValueError, "CSV.*missing columns"):
                    import_run(
                        cleaned_path,
                        prediction_path,
                        FIXTURES / "serving_report_small.json",
                        repository=repository,
                    )

                self._assert_repository_empty(repository)

    def test_non_object_report_is_rejected_without_writes(self) -> None:
        with TemporaryDirectory() as temp_dir:
            report_path = Path(temp_dir) / "report.json"
            report_path.write_text("[]", encoding="utf-8")
            repository = InMemoryRepository()

            with self.assertRaisesRegex(ValueError, "JSON object"):
                import_run(
                    FIXTURES / "serving_cleaned_small.csv",
                    FIXTURES / "serving_prediction_small.csv",
                    report_path,
                    repository=repository,
                )

        self._assert_repository_empty(repository)

    def _assert_repository_empty(self, repository: InMemoryRepository) -> None:
        self.assertEqual(repository.get_overview("run-1")["totalCustomers"], 0)
        self.assertEqual(repository.search_customers("run-1", {}), [])
        self.assertIsNone(repository.get_summary("run-1"))


if __name__ == "__main__":
    unittest.main()
