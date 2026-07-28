from __future__ import annotations

import csv
import json
import tempfile
import unittest
from pathlib import Path

from src.common.constants import RAW_COLUMNS
from src.common.exceptions import ReconciliationError
from src.module_a.jobs.jt_a2_train_test_split.driver import run_a2
from src.module_a.jobs.jt_a2_train_test_split.mapper import (
    map_row,
    split_bucket,
)
from src.module_a.jobs.jt_a2_train_test_split.partitioner import partition_for
from src.module_a.jobs.jt_a2_train_test_split.reducer import reduce_split_records
from src.module_a.jobs.jt_a3_quality_report.driver import run_a3
from src.module_a.jobs.jt_a3_quality_report.reducer import build_quality_report
from tests.unit.test_data_contracts import valid_raw_row


class DeterministicSplitTest(unittest.TestCase):
    def test_same_customer_always_has_same_bucket(self) -> None:
        first = split_bucket("7590-VHVEG")
        second = split_bucket("7590-VHVEG")

        self.assertEqual(first, second)
        self.assertGreaterEqual(first, 0)
        self.assertLess(first, 100)

    def test_mapper_uses_bucket_below_twenty_for_test(self) -> None:
        row = valid_raw_row()
        expected = "TEST" if split_bucket(row["customerID"]) < 20 else "TRAIN"

        record = map_row(row)

        self.assertEqual(record["recordType"], expected)

    def test_partitioner_maps_train_and_test_groups(self) -> None:
        self.assertEqual(partition_for("TRAIN"), 0)
        self.assertEqual(partition_for("TEST"), 1)

    def test_reducer_never_places_customer_in_both_sets(self) -> None:
        row = valid_raw_row()
        record = map_row(row)

        result = reduce_split_records([record, record])

        train_ids = {item["customerID"] for item in result.train_rows}
        test_ids = {item["customerID"] for item in result.test_rows}
        self.assertFalse(train_ids & test_ids)
        self.assertEqual(result.duplicate_count, 1)

    def test_driver_writes_train_test_and_manifest(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            valid_csv = root / "valid.csv"
            output_dir = root / "a2"
            rows = []
            for index in range(20):
                row = valid_raw_row()
                row["customerID"] = f"customer-{index:03d}"
                rows.append(row)
            with valid_csv.open("w", encoding="utf-8", newline="") as handle:
                writer = csv.DictWriter(handle, fieldnames=RAW_COLUMNS)
                writer.writeheader()
                writer.writerows(rows)

            manifest = run_a2(valid_csv, output_dir, run_id="unit-a2")

            self.assertEqual(manifest["validRows"], 20)
            self.assertEqual(
                manifest["validRows"],
                manifest["trainRows"] + manifest["testRows"],
            )
            self.assertEqual(manifest["duplicateCount"], 0)
            self.assertTrue((output_dir / "train.csv").exists())
            self.assertTrue((output_dir / "test.csv").exists())
            self.assertTrue((output_dir / "_SUCCESS").exists())


class QualityReportTest(unittest.TestCase):
    def test_report_reconciles_counts_and_calculates_reject_rate(self) -> None:
        report = build_quality_report(
            {
                "runId": "quality-run",
                "inputRows": 100,
                "validRows": 90,
                "invalidRows": 10,
                "errorCounts": {"bad numeric": 10},
            },
            {
                "runId": "quality-run",
                "validRows": 90,
                "trainRows": 72,
                "testRows": 18,
                "duplicateCount": 0,
            },
        )

        self.assertEqual(report["rejectRate"], 0.1)
        self.assertEqual(report["trainRows"], 72)
        self.assertEqual(report["testRows"], 18)

    def test_report_rejects_inconsistent_counts(self) -> None:
        with self.assertRaises(ReconciliationError):
            build_quality_report(
                {
                    "runId": "quality-run",
                    "inputRows": 10,
                    "validRows": 8,
                    "invalidRows": 1,
                    "errorCounts": {},
                },
                {
                    "runId": "quality-run",
                    "validRows": 8,
                    "trainRows": 6,
                    "testRows": 2,
                    "duplicateCount": 0,
                },
            )

    def test_a3_driver_persists_report_and_manifest(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            a1_path = root / "a1.json"
            a2_path = root / "a2.json"
            output_dir = root / "a3"
            a1_path.write_text(
                json.dumps(
                    {
                        "runId": "unit-a3",
                        "inputRows": 5,
                        "validRows": 4,
                        "invalidRows": 1,
                        "errorCounts": {"bad numeric": 1},
                    }
                ),
                encoding="utf-8",
            )
            a2_path.write_text(
                json.dumps(
                    {
                        "runId": "unit-a3",
                        "validRows": 4,
                        "trainRows": 3,
                        "testRows": 1,
                        "duplicateCount": 0,
                    }
                ),
                encoding="utf-8",
            )

            report = run_a3(
                a1_path,
                a2_path,
                output_dir,
                run_id="unit-a3",
            )

            self.assertEqual(report["status"], "SUCCESS")
            self.assertTrue((output_dir / "cleaning_report.json").exists())
            self.assertTrue((output_dir / "manifest.json").exists())
            self.assertTrue((output_dir / "_SUCCESS").exists())


if __name__ == "__main__":
    unittest.main()
