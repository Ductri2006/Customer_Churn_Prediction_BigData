from __future__ import annotations

import csv
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from src.common.constants import BATCH_REQUIRED_COLUMNS, RAW_COLUMNS
from src.ingestion.orchestrator import ingest_csv
from src.ingestion.schema_inspector import inspect_csv


def _row(customer_id: str, *, labeled: bool) -> dict[str, str]:
    source = {
        "customerID": customer_id,
        "gender": "Female",
        "SeniorCitizen": "0",
        "Partner": "Yes",
        "Dependents": "No",
        "tenure": "12",
        "PhoneService": "Yes",
        "MultipleLines": "No",
        "InternetService": "DSL",
        "OnlineSecurity": "Yes",
        "OnlineBackup": "No",
        "DeviceProtection": "No",
        "TechSupport": "Yes",
        "StreamingTV": "No",
        "StreamingMovies": "No",
        "Contract": "One year",
        "PaperlessBilling": "Yes",
        "PaymentMethod": "Mailed check",
        "MonthlyCharges": "50",
        "TotalCharges": "600",
    }
    if labeled:
        source["Churn"] = "No"
    return source


class IngestionTest(unittest.TestCase):
    def setUp(self) -> None:
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name)

    def _write(self, name: str, rows: list[dict[str, str]], *, labeled: bool) -> Path:
        path = self.root / name
        with path.open("w", encoding="utf-8", newline="") as handle:
            writer = csv.DictWriter(
                handle, fieldnames=RAW_COLUMNS if labeled else BATCH_REQUIRED_COLUMNS
            )
            writer.writeheader()
            writer.writerows(rows)
        return path

    def test_schema_inspector_routes_exact_labeled_and_unlabeled_contracts(self) -> None:
        labeled = self._write("labeled.csv", [_row("A", labeled=True)], labeled=True)
        unlabeled = self._write("unlabeled.csv", [_row("B", labeled=False)], labeled=False)
        self.assertEqual(inspect_csv(labeled).label_mode, "LABELED")
        self.assertEqual(inspect_csv(unlabeled).label_mode, "UNLABELED")

    def test_duplicate_within_file_is_rejected_before_publish(self) -> None:
        source = self._write(
            "duplicate.csv",
            [_row("A", labeled=True), _row("A", labeled=True)],
            labeled=True,
        )
        with self.assertRaisesRegex(ValueError, "duplicate customerID"):
            ingest_csv(source, self.root / "storage", ingest_id="ingest-1")
        self.assertFalse((self.root / "storage" / "datasets").exists())

    def test_labeled_dataset_is_immutable_and_ready_for_candidate(self) -> None:
        source = self._write("labeled.csv", [_row("A", labeled=True)], labeled=True)
        output = self.root / "storage"
        result = ingest_csv(source, output, ingest_id="ingest-1", auto_retrain=False)
        self.assertEqual(result["labelMode"], "LABELED")
        self.assertEqual(result["status"], "READY_FOR_CANDIDATE")
        dataset = output / "datasets" / result["datasetVersion"]
        self.assertTrue((dataset / "_SUCCESS").is_file())
        self.assertTrue((dataset / "raw" / source.name).is_file())
        with self.assertRaises(FileExistsError):
            ingest_csv(
                source,
                output,
                ingest_id="ingest-2",
                dataset_version=result["datasetVersion"],
                auto_retrain=False,
            )

    def test_historical_collision_is_warning_only(self) -> None:
        output = self.root / "storage"
        first = self._write("first.csv", [_row("A", labeled=True)], labeled=True)
        ingest_csv(first, output, ingest_id="ingest-1", auto_retrain=False)
        second = self._write("second.csv", [_row("A", labeled=True)], labeled=True)
        result = ingest_csv(second, output, ingest_id="ingest-2", auto_retrain=False)
        self.assertEqual(result["collisionWarnings"], ["A"])

    def test_unlabeled_routes_to_prediction_without_creating_labels(self) -> None:
        source = self._write("unlabeled.csv", [_row("U", labeled=False)], labeled=False)
        model = self.root / "model.joblib"
        model.write_bytes(b"placeholder")
        with (
            patch(
                "src.ingestion.orchestrator.load_model_artifact",
                return_value=(object(), {"modelVersion": "model-v1"}),
            ),
            patch("src.ingestion.orchestrator.run_module_c") as run_c,
            patch("src.ingestion.orchestrator.run_module_d") as run_d,
        ):
            result = ingest_csv(
                source, self.root / "storage", ingest_id="ingest-u", model_artifact=model
            )
        self.assertEqual(result["status"], "PREDICTED")
        self.assertEqual(result["candidateStatus"], "NOT_APPLICABLE")
        run_c.assert_called_once()
        run_d.assert_called_once()
        with source.open("r", encoding="utf-8") as handle:
            self.assertNotIn("Churn", next(csv.reader(handle)))

    def test_unlabeled_automatically_uses_active_registry_model(self) -> None:
        source = self._write("unlabeled-active.csv", [_row("U2", labeled=False)], labeled=False)
        output = self.root / "storage"
        active_model = output / "models" / "versions" / "model-active" / "churn_pipeline.joblib"
        active_model.parent.mkdir(parents=True)
        active_model.write_bytes(b"placeholder")
        (active_model.parent / "_SUCCESS").touch()
        events = output / "models" / "registry" / "events" / "00000000000000000001-event"
        events.mkdir(parents=True)
        (events / "event.json").write_text(
            '{"eventType":"PROMOTED","generation":1,"modelVersion":"model-active"}',
            encoding="utf-8",
        )
        (events / "_SUCCESS").touch()
        with (
            patch(
                "src.ingestion.orchestrator.load_model_artifact",
                return_value=(object(), {"modelVersion": "model-active"}),
            ),
            patch("src.ingestion.orchestrator.run_module_c") as run_c,
            patch("src.ingestion.orchestrator.run_module_d") as run_d,
        ):
            result = ingest_csv(source, output, ingest_id="ingest-active")
        self.assertEqual(result["status"], "PREDICTED")
        self.assertEqual(result["modelVersion"], "model-active")
        self.assertEqual(run_c.call_args.args[1], active_model)
        run_d.assert_called_once()


if __name__ == "__main__":
    unittest.main()
