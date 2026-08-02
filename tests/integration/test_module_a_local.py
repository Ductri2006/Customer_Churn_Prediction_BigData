from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from src.module_a.run import run_module_a
from src.storage.local_filesystem import LocalFilesystemStorage


FIXTURE = Path(__file__).parents[1] / "fixtures" / "telco_test.csv"


class ModuleALocalIntegrationTest(unittest.TestCase):
    def test_a1_a2_a3_are_published_as_one_complete_module(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            output_root = Path(temporary) / "runs"

            summary = run_module_a(
                FIXTURE,
                output_root,
                run_id="module-a-local",
            )

            module_root = output_root / "module-a-local" / "module-a"
            self.assertEqual(summary["inputRows"], 40)
            self.assertEqual(
                summary["inputRows"],
                summary["validRows"] + summary["invalidRows"],
            )
            self.assertEqual(
                summary["validRows"],
                summary["trainRows"] + summary["testRows"],
            )
            self.assertTrue((module_root / "_SUCCESS").exists())
            self.assertTrue((module_root / "valid" / "valid.csv").exists())
            self.assertTrue((module_root / "train" / "train.csv").exists())
            self.assertTrue((module_root / "test" / "test.csv").exists())
            self.assertTrue(
                (module_root / "quality" / "cleaning_report.json").exists()
            )
            self.assertFalse((module_root / "stage").exists())

            a1_manifest = json.loads(
                (module_root / "manifests" / "a1_manifest.json").read_text(
                    encoding="utf-8"
                )
            )
            a2_manifest = json.loads(
                (module_root / "manifests" / "a2_manifest.json").read_text(
                    encoding="utf-8"
                )
            )
            self.assertEqual(
                a1_manifest["localMapReduceCounters"]["mapperTasks"], 3
            )
            self.assertEqual(
                a2_manifest["localMapReduceCounters"]["mapperTasks"], 3
            )

            persisted = json.loads(
                (module_root / "quality" / "cleaning_report.json").read_text(
                    encoding="utf-8"
                )
            )
            self.assertEqual(persisted["runId"], "module-a-local")

    def test_existing_run_is_not_overwritten(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            output_root = Path(temporary) / "runs"
            run_module_a(FIXTURE, output_root, run_id="module-a-duplicate")

            with self.assertRaises(FileExistsError):
                run_module_a(FIXTURE, output_root, run_id="module-a-duplicate")

    def test_injected_storage_controls_publish_and_cleanup(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            output_root = Path(temporary) / "runs"
            storage = LocalFilesystemStorage(output_root)
            storage.publish = Mock(wraps=storage.publish)
            storage.cleanup = Mock(wraps=storage.cleanup)

            run_module_a(
                FIXTURE,
                output_root,
                run_id="module-a-storage",
                storage=storage,
            )

            storage.publish.assert_called_once()
            storage.cleanup.assert_not_called()

            with patch("src.module_a.run.run_a2", side_effect=RuntimeError("boom")):
                with self.assertRaisesRegex(RuntimeError, "boom"):
                    run_module_a(
                        FIXTURE,
                        output_root,
                        run_id="module-a-failed",
                        storage=storage,
                    )

            storage.cleanup.assert_called_once()
            self.assertFalse(
                (output_root / "module-a-failed" / "module-a").exists()
            )

    def test_publish_failure_after_success_marker_cleans_once(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            output_root = Path(temporary) / "runs"
            storage = LocalFilesystemStorage(output_root)
            real_cleanup = storage.cleanup
            storage.cleanup = Mock(wraps=real_cleanup)

            def fail_publish(staging: object, destination: object, **kwargs: object) -> None:
                self.assertTrue(staging.local_path.joinpath("_SUCCESS").is_file())
                raise RuntimeError("publish failed after success")

            storage.publish = Mock(side_effect=fail_publish)

            with self.assertRaisesRegex(RuntimeError, "publish failed after success"):
                run_module_a(
                    FIXTURE,
                    output_root,
                    run_id="module-a-publish-failed",
                    storage=storage,
                )

            storage.cleanup.assert_called_once()
            self.assertFalse(
                (output_root / "module-a-publish-failed" / "module-a").exists()
            )


if __name__ == "__main__":
    unittest.main()
