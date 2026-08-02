from __future__ import annotations

import csv
import json
import tempfile
import unittest
from pathlib import Path

import pandas as pd

from src.common.constants import RAW_COLUMNS
from src.module_b.evaluation import deterministic_stratified_split
from src.module_b.model_registry import ModelRegistry
from src.module_b.promotion import train_candidate
from src.module_b.quality_gates import QualityGateConfig, evaluate_quality_gate
from src.ingestion.orchestrator import ingest_csv


def _training_row(index: int, churn: bool) -> dict[str, str]:
    return {
        "customerID": f"C{index:04d}",
        "gender": "Female" if index % 2 else "Male",
        "SeniorCitizen": "0",
        "Partner": "No" if churn else "Yes",
        "Dependents": "No",
        "tenure": str(2 + index % 60),
        "PhoneService": "Yes",
        "MultipleLines": "No",
        "InternetService": "Fiber optic" if churn else "DSL",
        "OnlineSecurity": "No" if churn else "Yes",
        "OnlineBackup": "No",
        "DeviceProtection": "No",
        "TechSupport": "No" if churn else "Yes",
        "StreamingTV": "Yes",
        "StreamingMovies": "No",
        "Contract": "Month-to-month" if churn else "Two year",
        "PaperlessBilling": "Yes",
        "PaymentMethod": "Electronic check" if churn else "Bank transfer (automatic)",
        "MonthlyCharges": "90" if churn else "45",
        "TotalCharges": str((2 + index % 60) * (90 if churn else 45)),
        "Churn": "Yes" if churn else "No",
    }


class ModelPromotionTest(unittest.TestCase):
    def setUp(self) -> None:
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name)
        self.csv = self.root / "labeled.csv"
        rows = [_training_row(index, index >= 100) for index in range(200)]
        with self.csv.open("w", encoding="utf-8", newline="") as handle:
            writer = csv.DictWriter(handle, fieldnames=RAW_COLUMNS)
            writer.writeheader()
            writer.writerows(rows)

    def test_split_is_deterministic_stratified_and_non_overlapping(self) -> None:
        frame = pd.read_csv(self.csv, dtype=str, keep_default_na=False)
        first, manifest = deterministic_stratified_split(frame, seed="seed-1")
        second, _ = deterministic_stratified_split(frame, seed="seed-1")
        self.assertEqual(manifest["rows"], {
            "training": 112,
            "validation": 28,
            "promotionEvaluation": 20,
            "finalTest": 40,
        })
        all_ids: set[str] = set()
        for name in first:
            self.assertEqual(list(first[name]["customerID"]), list(second[name]["customerID"]))
            ids = set(first[name]["customerID"])
            self.assertFalse(all_ids & ids)
            all_ids |= ids
            self.assertEqual(set(first[name]["Churn"]), {"Yes", "No"})
        self.assertEqual(len(all_ids), 200)

    def test_candidate_is_promoted_and_registry_resolves_latest_event(self) -> None:
        result = train_candidate(
            self.csv,
            self.root / "models",
            dataset_version="dataset-1",
            training_run_id="ingest-1",
            model_version="model-v1",
            gate_config=QualityGateConfig(minimum_rows=10, minimum_rows_per_class=5),
        )
        self.assertEqual(result["candidateStatus"], "PROMOTED")
        self.assertEqual(result["activeModelVersion"], "model-v1")
        registry = ModelRegistry(self.root / "models")
        self.assertEqual(registry.resolve_active()["modelVersion"], "model-v1")
        self.assertTrue((registry.model_directory("model-v1") / "_SUCCESS").is_file())

    def test_rejected_candidate_is_kept_but_does_not_become_active(self) -> None:
        result = train_candidate(
            self.csv,
            self.root / "models-reject",
            dataset_version="dataset-2",
            training_run_id="ingest-2",
            model_version="model-rejected",
            gate_config=QualityGateConfig(
                minimum_rows=10,
                minimum_rows_per_class=5,
                minimum_f1=1.1,
            ),
        )
        self.assertEqual(result["candidateStatus"], "REJECTED")
        self.assertIsNone(result["activeModelVersion"])
        self.assertTrue(Path(result["modelPath"]).is_file())

    def test_rollback_appends_event_and_never_retrains(self) -> None:
        models = self.root / "models-rollback"
        for version in ("model-v1", "model-v2"):
            directory = models / "versions" / version
            directory.mkdir(parents=True)
            (directory / "_SUCCESS").touch()
        registry = ModelRegistry(models)
        registry.append_event("PROMOTED", "model-v1")
        registry.append_event("PROMOTED", "model-v2")
        event = registry.rollback("model-v1")
        self.assertEqual(event["eventType"], "ROLLED_BACK")
        self.assertEqual(registry.resolve_active()["modelVersion"], "model-v1")

    def test_quality_gate_detects_active_model_regression(self) -> None:
        report = evaluate_quality_gate(
            {"evaluatedRows": 100, "f1": 0.70, "recall": 0.70},
            class_counts={"No": 50, "Yes": 50},
            active_metrics={"f1": 0.90, "recall": 0.90},
            config=QualityGateConfig(maximum_f1_regression=0.05, maximum_recall_regression=0.05),
            artifact_format_version=1,
        )
        self.assertFalse(report["passed"])
        self.assertFalse(report["checks"]["maximumF1Regression"])

    def test_labeled_ingest_automatically_retrains_promotes_and_reports(self) -> None:
        output = self.root / "automated"
        automated_csv = self.root / "automated.csv"
        with automated_csv.open("w", encoding="utf-8", newline="") as handle:
            writer = csv.DictWriter(handle, fieldnames=RAW_COLUMNS)
            writer.writeheader()
            writer.writerows(
                _training_row(index, index >= 300) for index in range(600)
            )
        result = ingest_csv(automated_csv, output, ingest_id="auto-1")
        self.assertEqual(result["status"], "COMPLETED")
        self.assertEqual(result["candidateStatus"], "PROMOTED")
        self.assertTrue(Path(result["predictionPath"]).is_file())
        self.assertTrue(Path(result["reportPath"]).is_file())
        self.assertTrue((output / "models" / "registry" / "events").is_dir())
        self.assertTrue(Path(result["moduleAPath"]).is_dir())
        self.assertTrue(Path(result["trainingPath"]).is_file())
        self.assertTrue(Path(result["finalTestPath"]).is_file())
        self.assertFalse((output / "runs" / "auto-1" / "module-a" / "stage").exists())
        self.assertFalse((output / "runs" / "auto-1" / "module-c" / "stage").exists())

        model_manifest = json.loads(
            (
                output
                / "models"
                / "versions"
                / str(result["candidateModelVersion"])
                / "model_manifest.json"
            ).read_text(encoding="utf-8")
        )
        split_manifest = model_manifest["splitManifest"]
        self.assertEqual(split_manifest["source"], "MODULE_A_TRAIN_TEST")
        self.assertEqual(split_manifest["ratios"], {
            "training": 0.56,
            "validation": 0.14,
            "promotionEvaluation": 0.10,
            "finalTest": 0.20,
        })
        self.assertEqual(
            sum(split_manifest["rows"].values()),
            600,
        )


if __name__ == "__main__":
    unittest.main()
