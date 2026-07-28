from __future__ import annotations

import csv
import json
import tempfile
import unittest
from pathlib import Path

from src.common.constants import RAW_COLUMNS
from src.module_a.jobs.jt_a1_validate_clean.combiner import combine_records
from src.module_a.jobs.jt_a1_validate_clean.driver import run_a1
from src.module_a.jobs.jt_a1_validate_clean.mapper import map_row
from src.module_a.jobs.jt_a1_validate_clean.partitioner import partition_for
from src.module_a.jobs.jt_a1_validate_clean.reducer import reduce_records
from tests.unit.test_data_contracts import valid_raw_row


class ValidateAndCleanJobTest(unittest.TestCase):
    def test_valid_row_emits_clean_record(self) -> None:
        records = map_row(valid_raw_row(), row_number=2)

        self.assertEqual(len(records), 1)
        self.assertEqual(records[0]["recordType"], "VALID")
        self.assertEqual(records[0]["key"], "7590-VHVEG")
        self.assertEqual(records[0]["row"]["tenure"], 1)

    def test_invalid_row_emits_rejected_record_and_error_counter(self) -> None:
        row = valid_raw_row()
        row["MonthlyCharges"] = "khong-phai-so"

        records = map_row(row, row_number=8)

        self.assertEqual([record["recordType"] for record in records], [
            "REJECTED",
            "ERROR_COUNTER",
        ])
        self.assertIn("MonthlyCharges", records[0]["errorReason"])
        self.assertEqual(records[0]["rowNumber"], 8)
        self.assertEqual(records[1]["count"], 1)

    def test_combiner_sums_only_error_counters(self) -> None:
        invalid = valid_raw_row()
        invalid["tenure"] = "bad"
        records = map_row(invalid, row_number=2) + map_row(
            invalid, row_number=3
        )

        combined = combine_records(records)

        counters = [
            record for record in combined if record["recordType"] == "ERROR_COUNTER"
        ]
        rejected = [
            record for record in combined if record["recordType"] == "REJECTED"
        ]
        self.assertEqual(len(counters), 1)
        self.assertEqual(counters[0]["count"], 2)
        self.assertEqual(len(rejected), 2)

    def test_partitioner_maps_logical_record_groups(self) -> None:
        self.assertEqual(partition_for("VALID"), 0)
        self.assertEqual(partition_for("REJECTED"), 1)
        self.assertEqual(partition_for("ERROR_COUNTER"), 2)

    def test_duplicate_customer_id_is_rejected_after_first_occurrence(self) -> None:
        first = map_row(valid_raw_row(), row_number=2)[0]
        duplicate = map_row(valid_raw_row(), row_number=3)[0]

        result = reduce_records([first, duplicate])

        self.assertEqual(len(result.valid_rows), 1)
        self.assertEqual(len(result.rejected_rows), 1)
        self.assertEqual(
            result.rejected_rows[0]["errorReason"], "duplicate customerID"
        )
        self.assertEqual(result.error_counts["duplicate customerID"], 1)

    def test_driver_writes_outputs_and_reconciles_counters(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            input_csv = root / "raw.csv"
            output_dir = root / "a1"
            valid = valid_raw_row()
            invalid = {**valid_raw_row(), "customerID": "BAD-ROW", "tenure": "x"}
            duplicate = {**valid_raw_row()}
            with input_csv.open("w", encoding="utf-8", newline="") as handle:
                writer = csv.DictWriter(handle, fieldnames=RAW_COLUMNS)
                writer.writeheader()
                writer.writerows([valid, invalid, duplicate])

            manifest = run_a1(input_csv, output_dir, run_id="unit-a1")

            self.assertEqual(manifest["inputRows"], 3)
            self.assertEqual(manifest["validRows"], 1)
            self.assertEqual(manifest["invalidRows"], 2)
            self.assertEqual(
                manifest["inputRows"],
                manifest["validRows"] + manifest["invalidRows"],
            )
            self.assertTrue((output_dir / "valid.csv").exists())
            self.assertTrue((output_dir / "rejected.csv").exists())
            self.assertTrue((output_dir / "_SUCCESS").exists())
            persisted = json.loads(
                (output_dir / "manifest.json").read_text(encoding="utf-8")
            )
            self.assertEqual(persisted["runId"], "unit-a1")


if __name__ == "__main__":
    unittest.main()
