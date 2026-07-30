from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from src.module_a.run import run_module_a


FIXTURE = Path(__file__).parents[1] / "fixtures" / "telco_small.csv"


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


if __name__ == "__main__":
    unittest.main()
