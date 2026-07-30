from __future__ import annotations

import csv
import io
import json
import unittest

from src.common.constants import RAW_COLUMNS
from src.common.streaming_protocol import decode_record, encode_record
from src.module_a.streaming import (
    run_a1_mapper,
    run_a1_reducer,
    run_a2_mapper,
    run_a2_reducer,
    run_a3_mapper,
    run_a3_reducer,
)
from tests.unit.test_data_contracts import valid_raw_row


def csv_lines(rows: list[dict[str, str]]) -> str:
    output = io.StringIO()
    writer = csv.DictWriter(output, fieldnames=RAW_COLUMNS, lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
    return output.getvalue()


def decoded_lines(output: io.StringIO) -> list[tuple[str, dict[str, object]]]:
    return [
        decode_record(line)
        for line in output.getvalue().splitlines()
        if line.strip()
    ]


class ModuleAStreamingTest(unittest.TestCase):
    def test_a1_mapper_emits_valid_rejected_and_counter_records(self) -> None:
        good = valid_raw_row()
        bad = {**valid_raw_row(), "customerID": "bad-1", "tenure": "oops"}
        output = io.StringIO()

        run_a1_mapper(io.StringIO(csv_lines([good, bad])), output)

        records = decoded_lines(output)
        record_types = [payload["recordType"] for _, payload in records]
        self.assertEqual(record_types.count("VALID"), 1)
        self.assertEqual(record_types.count("REJECTED"), 1)
        self.assertEqual(record_types.count("ERROR_COUNTER"), 1)

    def test_a1_reducer_rejects_duplicate_customer(self) -> None:
        row = valid_raw_row()
        payload = {
            "recordType": "VALID",
            "key": row["customerID"],
            "rowNumber": 2,
            "row": row,
            "rawRecord": row,
        }
        reducer_input = "\n".join(
            [
                encode_record(f"0|{row['customerID']}", payload),
                encode_record(
                    f"0|{row['customerID']}", {**payload, "rowNumber": 3}
                ),
            ]
        )
        output = io.StringIO()

        run_a1_reducer(io.StringIO(reducer_input), output)

        records = decoded_lines(output)
        self.assertEqual([key for key, _ in records].count("VALID"), 1)
        self.assertEqual([key for key, _ in records].count("REJECTED"), 1)
        self.assertEqual(
            [key for key, _ in records].count("ERROR_COUNTER"), 1
        )

    def test_a2_streaming_preserves_the_deterministic_assignment(self) -> None:
        row = valid_raw_row()
        mapped = io.StringIO()
        run_a2_mapper(io.StringIO(csv_lines([row])), mapped, test_percentage=20)
        reduced = io.StringIO()

        run_a2_reducer(io.StringIO(mapped.getvalue()), reduced)

        records = decoded_lines(reduced)
        self.assertEqual(len(records), 1)
        self.assertIn(records[0][0], {"TRAIN", "TEST"})
        self.assertEqual(records[0][1]["row"]["customerID"], row["customerID"])

    def test_a3_streaming_builds_one_reconciled_report(self) -> None:
        source = "\n".join(
            [
                encode_record(
                    "A1",
                    {
                        "runId": "stream-a3",
                        "inputRows": 10,
                        "validRows": 8,
                        "invalidRows": 2,
                        "errorCounts": {"bad": 2},
                    },
                ),
                encode_record(
                    "A2",
                    {
                        "runId": "stream-a3",
                        "validRows": 8,
                        "trainRows": 6,
                        "testRows": 2,
                        "duplicateCount": 0,
                    },
                ),
            ]
        )
        mapped = io.StringIO()
        run_a3_mapper(io.StringIO(source), mapped)
        reduced = io.StringIO()

        run_a3_reducer(io.StringIO(mapped.getvalue()), reduced)

        key, report = decoded_lines(reduced)[0]
        self.assertEqual(key, "QUALITY")
        self.assertEqual(report["runId"], "stream-a3")
        self.assertEqual(report["rejectRate"], 0.2)


if __name__ == "__main__":
    unittest.main()
