from __future__ import annotations

import csv
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

import pandas as pd

from src.common.constants import PREDICTION_DETAIL_COLUMNS
from src.common.exceptions import ContractError
from src.module_a.run import run_module_a
from src.module_b.training.train import train_model
from src.module_c.run import run_module_c
from src.module_d.run import run_module_d
from src.storage.local_filesystem import LocalFilesystemStorage


FIXTURE = Path(__file__).parents[1] / "fixtures" / "telco_test.csv"


class ModuleBToCIntegrationTest(unittest.TestCase):
    def setUp(self) -> None:
        self.temporary = tempfile.TemporaryDirectory()
        self.root = Path(self.temporary.name)
        self.model_dir = self.root / "model"
        self.storage = LocalFilesystemStorage(self.root)
        self.storage.publish = Mock(wraps=self.storage.publish)
        self.manifest = train_model(
            FIXTURE,
            self.model_dir,
            training_run_id="train-integration",
            model_version="model-integration-v1",
            storage=self.storage,
        )

    def tearDown(self) -> None:
        self.temporary.cleanup()

    def test_end_to_end_outputs_reconcile(self) -> None:
        summary = run_module_c(
            FIXTURE,
            self.model_dir / "churn_pipeline.joblib",
            self.root / "runs",
            run_id="batch-integration",
            expected_model_version="model-integration-v1",
            storage=self.storage,
        )
        self.assertEqual(self.storage.publish.call_count, 2)
        self.assertEqual(
            summary["totals"]["inputRows"],
            summary["totals"]["scoredRows"] + summary["totals"]["rejectedRows"],
        )
        self.assertEqual(
            summary["totals"]["scoredRows"],
            sum(summary["classificationCounts"].values()),
        )
        self.assertEqual(
            summary["totals"]["scoredRows"],
            sum(summary["riskCounts"].values()),
        )
        self.assertEqual(summary["threshold"], self.manifest["threshold"])

        details_path = (
            self.root
            / "runs"
            / "batch-integration"
            / "module-c"
            / "details"
            / "prediction_detail.csv"
        )
        with details_path.open("r", encoding="utf-8", newline="") as handle:
            reader = csv.DictReader(handle)
            self.assertEqual(reader.fieldnames, PREDICTION_DETAIL_COLUMNS)
            rows = list(reader)
        self.assertTrue(rows)
        self.assertTrue(
            all(row["modelVersion"] == "model-integration-v1" for row in rows)
        )
        self.assertTrue(all(row["runId"] == "batch-integration" for row in rows))

    def test_unlabelled_batch_and_bad_row(self) -> None:
        frame = pd.read_csv(FIXTURE).head(5).drop(columns=["Churn"])
        frame["MonthlyCharges"] = frame["MonthlyCharges"].astype("string")
        frame.loc[1, "MonthlyCharges"] = "not-a-number"
        batch_path = self.root / "unlabelled.csv"
        frame.to_csv(batch_path, index=False)

        summary = run_module_c(
            batch_path,
            self.model_dir / "churn_pipeline.joblib",
            self.root / "runs",
            run_id="batch-unlabelled",
        )
        self.assertEqual(summary["totals"]["inputRows"], 5)
        self.assertEqual(summary["totals"]["scoredRows"], 4)
        self.assertEqual(summary["totals"]["rejectedRows"], 1)

        summary_path = (
            self.root
            / "runs"
            / "batch-unlabelled"
            / "module-c"
            / "summary"
            / "prediction_summary.json"
        )
        persisted = json.loads(summary_path.read_text(encoding="utf-8"))
        self.assertEqual(persisted["status"], "SUCCESS")

    def test_missing_batch_column_fails_before_publish(self) -> None:
        frame = pd.read_csv(FIXTURE).head(3).drop(columns=["Contract"])
        batch_path = self.root / "missing-contract.csv"
        frame.to_csv(batch_path, index=False)

        with self.assertRaises(ContractError):
            run_module_c(
                batch_path,
                self.model_dir / "churn_pipeline.joblib",
                self.root / "runs",
                run_id="batch-bad-schema",
            )
        self.assertFalse((self.root / "runs" / "batch-bad-schema").exists())

    def test_duplicate_customer_is_rejected(self) -> None:
        frame = pd.read_csv(FIXTURE).head(3)
        duplicated = pd.concat([frame, frame.iloc[[0]]], ignore_index=True)
        batch_path = self.root / "duplicate.csv"
        duplicated.to_csv(batch_path, index=False)

        summary = run_module_c(
            batch_path,
            self.model_dir / "churn_pipeline.joblib",
            self.root / "runs",
            run_id="batch-duplicate",
        )
        self.assertEqual(summary["totals"]["inputRows"], 4)
        self.assertEqual(summary["totals"]["scoredRows"], 3)
        self.assertEqual(summary["totals"]["rejectedRows"], 1)

    def test_model_publish_preserves_legacy_replace_behavior(self) -> None:
        manifest = train_model(
            FIXTURE,
            self.model_dir,
            training_run_id="train-integration-second",
            model_version="model-integration-v2",
            storage=self.storage,
        )

        persisted = json.loads(
            (self.model_dir / "model_manifest.json").read_text(encoding="utf-8")
        )
        self.assertEqual(manifest["modelVersion"], "model-integration-v2")
        self.assertEqual(persisted["modelVersion"], "model-integration-v2")
        self.assertEqual(persisted["trainingRunId"], "train-integration-second")
        self.assertTrue((self.model_dir / "_SUCCESS").is_file())
        self.assertEqual(
            {path.name for path in self.model_dir.iterdir()},
            {
                "_SUCCESS",
                "churn_pipeline.joblib",
                "metrics.json",
                "model_manifest.json",
            },
        )
        from src.common.model_artifact import load_model_artifact

        _, metadata = load_model_artifact(
            self.model_dir / "churn_pipeline.joblib",
            expected_model_version="model-integration-v2",
        )
        self.assertEqual(metadata["trainingRunId"], "train-integration-second")

    def test_model_failure_does_not_publish_partial_output(self) -> None:
        failed_model = self.root / "failed-model"
        with patch(
            "src.module_b.training.train.save_model_artifact",
            side_effect=RuntimeError("artifact failure"),
        ):
            with self.assertRaisesRegex(RuntimeError, "artifact failure"):
                train_model(
                    FIXTURE,
                    failed_model,
                    training_run_id="failed-training",
                    model_version="failed-model-v1",
                    storage=self.storage,
                )

        self.assertFalse(failed_model.exists())
        self.assertFalse(any(self.root.glob(".failed-model.*.staging")))

    def test_failed_model_replacement_keeps_previous_complete_artifact(self) -> None:
        with patch(
            "src.module_b.training.train.save_model_artifact",
            side_effect=RuntimeError("replacement artifact failure"),
        ):
            with self.assertRaisesRegex(RuntimeError, "replacement artifact failure"):
                train_model(
                    FIXTURE,
                    self.model_dir,
                    training_run_id="replacement-failed",
                    model_version="model-integration-v2",
                    storage=self.storage,
                )

        persisted = json.loads(
            (self.model_dir / "model_manifest.json").read_text(encoding="utf-8")
        )
        self.assertEqual(persisted["modelVersion"], "model-integration-v1")
        self.assertTrue((self.model_dir / "_SUCCESS").is_file())

    def test_local_a_to_b_to_c_to_d_output_layout_is_preserved(self) -> None:
        run_id = "local-full-chain"
        output_root = self.root / "full-chain-runs"
        chain_storage = LocalFilesystemStorage(self.root)
        run_module_a(
            FIXTURE,
            output_root,
            run_id=run_id,
            storage=chain_storage,
        )
        model_dir = self.root / "models" / "model-full-chain-v1"
        train_model(
            output_root / run_id / "module-a" / "train" / "train.csv",
            model_dir,
            training_run_id="train-full-chain",
            model_version="model-full-chain-v1",
            storage=chain_storage,
        )
        run_module_c(
            output_root / run_id / "module-a" / "test" / "test.csv",
            model_dir / "churn_pipeline.joblib",
            output_root,
            run_id=run_id,
            expected_model_version="model-full-chain-v1",
            storage=chain_storage,
        )
        run_module_d(
            output_root / run_id / "module-c" / "details" / "prediction_detail.csv",
            output_root,
            run_id=run_id,
            model_version="model-full-chain-v1",
            storage=chain_storage,
        )

        run_root = output_root / run_id
        for module in ("module-a", "module-c", "module-d"):
            self.assertTrue((run_root / module / "_SUCCESS").is_file())
        self.assertFalse((run_root / "module-c" / "stage").exists())
        self.assertFalse((run_root / "module-d" / "stage").exists())
        self.assertTrue((model_dir / "_SUCCESS").is_file())
        self.assertTrue(
            (run_root / "module-d" / "reports" / "final_report.json").is_file()
        )

    def test_relative_output_roots_are_resolved_once_for_all_modules(self) -> None:
        old_cwd = Path.cwd()
        fixture = FIXTURE.resolve()
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            os.chdir(root)
            try:
                for explicit_storage in (False, True):
                    with self.subTest(explicit_storage=explicit_storage):
                        namespace = "explicit" if explicit_storage else "legacy"
                        storage = (
                            LocalFilesystemStorage(root)
                            if explicit_storage
                            else None
                        )
                        run_id = f"relative-{namespace}"
                        model_version = f"relative-model-{namespace}"

                        a_summary = run_module_a(
                            fixture,
                            Path("a-runs"),
                            run_id=run_id,
                            storage=storage,
                        )
                        model_dir = Path("models") / model_version
                        train_model(
                            Path("a-runs")
                            / run_id
                            / "module-a"
                            / "train"
                            / "train.csv",
                            model_dir,
                            training_run_id=f"training-{namespace}",
                            model_version=model_version,
                            storage=storage,
                        )
                        c_summary = run_module_c(
                            fixture,
                            model_dir / "churn_pipeline.joblib",
                            Path("c-runs"),
                            run_id=run_id,
                            expected_model_version=model_version,
                            storage=storage,
                        )
                        prediction = (
                            Path("c-runs")
                            / run_id
                            / "module-c"
                            / "details"
                            / "prediction_detail.csv"
                        )
                        d_summary = run_module_d(
                            prediction,
                            Path("d-runs"),
                            run_id=run_id,
                            model_version=model_version,
                            storage=storage,
                        )

                        expected_a = root / "a-runs" / run_id / "module-a"
                        expected_b = root / "models" / model_version
                        expected_c = root / "c-runs" / run_id / "module-c"
                        expected_d = root / "d-runs" / run_id / "module-d"
                        for path in (expected_a, expected_b, expected_c, expected_d):
                            self.assertTrue((path / "_SUCCESS").is_file(), path)

                        self.assertEqual(
                            Path(a_summary["publishedModulePath"]), expected_a
                        )
                        self.assertEqual(
                            Path(c_summary["publishedRunPath"]), expected_c.parent
                        )
                        self.assertEqual(
                            Path(d_summary["publishedModulePath"]), expected_d
                        )
                        from src.common.model_artifact import load_model_artifact

                        _, metadata = load_model_artifact(
                            expected_b / "churn_pipeline.joblib",
                            expected_model_version=model_version,
                        )
                        self.assertEqual(metadata["modelVersion"], model_version)

                        combined_text = "\n".join(
                            path.read_text(encoding="utf-8", errors="ignore")
                            for path in root.rglob("*.json")
                        )
                        for duplicated in (
                            "a-runs\\a-runs",
                            "models\\models",
                            "c-runs\\c-runs",
                            "d-runs\\d-runs",
                            "a-runs/a-runs",
                            "models/models",
                            "c-runs/c-runs",
                            "d-runs/d-runs",
                        ):
                            self.assertNotIn(duplicated, combined_text)
            finally:
                os.chdir(old_cwd)

    def test_module_c_cleanup_failure_after_publish_is_only_a_warning(self) -> None:
        output_root = self.root / "runs"
        run_module_a(FIXTURE, output_root, run_id="module-c-commit")
        storage = LocalFilesystemStorage(self.root)
        real_cleanup = storage.cleanup
        storage.cleanup = Mock(side_effect=RuntimeError("housekeeping failed"))

        with self.assertLogs("src.module_c.run", level="WARNING"):
            summary = run_module_c(
                FIXTURE,
                self.model_dir / "churn_pipeline.joblib",
                output_root,
                run_id="module-c-commit",
                expected_model_version="model-integration-v1",
                storage=storage,
            )

        final = output_root / "module-c-commit" / "module-c"
        self.assertEqual(summary["jobs"]["C3"], "SUCCESS")
        self.assertTrue((final / "_SUCCESS").is_file())
        storage.cleanup.assert_called_once()
        storage.cleanup = real_cleanup

    def test_module_c_precommit_failure_cleans_at_most_once(self) -> None:
        output_root = self.root / "precommit-runs"
        storage = LocalFilesystemStorage(self.root)
        storage.publish = Mock(side_effect=RuntimeError("publish failed"))
        storage.cleanup = Mock(side_effect=RuntimeError("cleanup also failed"))

        with self.assertLogs("src.module_c.run", level="WARNING"):
            with self.assertRaisesRegex(RuntimeError, "publish failed"):
                run_module_c(
                    FIXTURE,
                    self.model_dir / "churn_pipeline.joblib",
                    output_root,
                    run_id="module-c-precommit",
                    expected_model_version="model-integration-v1",
                    storage=storage,
                )

        storage.cleanup.assert_called_once()
        self.assertFalse((output_root / "module-c-precommit").exists())


if __name__ == "__main__":
    unittest.main()
