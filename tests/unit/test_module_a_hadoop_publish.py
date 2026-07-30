from __future__ import annotations

import csv
import io
import json
import tempfile
import unittest
from pathlib import Path

from src.common.constants import RAW_COLUMNS
from src.common.streaming_protocol import encode_record
from src.module_a.hadoop_publish import (
    publish_a1_records,
    publish_a2_records,
    publish_a3_records,
)
from tests.unit.test_data_contracts import valid_raw_row


class ModuleAHadoopPublishTest(unittest.TestCase):
    def test_a1_tagged_records_are_published_as_csv_and_manifest(self) -> None:
        row = valid_raw_row()
        tagged = "\n".join(
            [encode_record("VALID", {"recordType": "VALID", "row": row})]
        )
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            input_csv = root / "raw.csv"
            with input_csv.open("w", encoding="utf-8", newline="") as handle:
                writer = csv.DictWriter(handle, fieldnames=RAW_COLUMNS)
                writer.writeheader()
                writer.writerow(row)
            output = root / "a1"

            manifest = publish_a1_records(
                io.StringIO(tagged), input_csv, output, run_id="a1-publish"
            )

            self.assertEqual(manifest["inputRows"], 1)
            self.assertEqual(manifest["validRows"], 1)
            self.assertTrue((output / "_SUCCESS").exists())

    def test_a2_tagged_records_are_published_as_split_csv(self) -> None:
        row = valid_raw_row()
        tagged = encode_record("TRAIN", {"recordType": "TRAIN", "row": row})
        with tempfile.TemporaryDirectory() as temporary:
            output = Path(temporary) / "a2"
            manifest = publish_a2_records(
                io.StringIO(tagged), output, run_id="a2-publish", input_rows=1
            )

            self.assertEqual(manifest["trainRows"], 1)
            self.assertEqual(manifest["testRows"], 0)
            self.assertTrue((output / "split_manifest.json").exists())

    def test_a3_tagged_quality_record_is_published(self) -> None:
        tagged = encode_record(
            "QUALITY",
            {
                "status": "SUCCESS",
                "runId": "a3-publish",
                "inputRows": 1,
                "validRows": 1,
                "invalidRows": 0,
                "trainRows": 1,
                "testRows": 0,
                "duplicateCount": 0,
                "rejectRate": 0.0,
                "errorCounts": {},
            },
        )
        with tempfile.TemporaryDirectory() as temporary:
            output = Path(temporary) / "a3"
            report = publish_a3_records(io.StringIO(tagged), output, run_id="a3-publish")

            self.assertEqual(report["runId"], "a3-publish")
            self.assertTrue((output / "cleaning_report.json").exists())


if __name__ == "__main__":
    unittest.main()
