from __future__ import annotations

import argparse
import csv
import json
import sys
from pathlib import Path
from typing import Any

from src.common.constants import RAW_COLUMNS
from src.common.data_contracts import require_raw_columns
from src.common.io_utils import validate_identifier, write_csv_atomic, write_json_atomic
from src.common.time_utils import utc_now_iso
from src.execution import LocalMapReduceConfig, run_local_mapreduce
from src.module_a.jobs.jt_a1_validate_clean.mapper import map_row


REJECTED_COLUMNS = [
    "runId",
    "processedAt",
    "sourceFile",
    "rowNumber",
    "customerID",
    "errorReason",
    "rawRecord",
]


def run_a1(
    input_csv: Path,
    output_dir: Path,
    *,
    run_id: str,
    execution_config: LocalMapReduceConfig | None = None,
) -> dict[str, Any]:
    """Chạy JT-A1 bằng mapper/combiner/reducer của Concept 1 trên máy local."""

    validate_identifier(run_id, "run_id")
    if output_dir.exists():
        raise FileExistsError(f"JT-A1 output đã tồn tại: {output_dir}")

    def input_records():
        with input_csv.open("r", encoding="utf-8-sig", newline="") as handle:
            reader = csv.DictReader(handle)
            if reader.fieldnames is None:
                raise ValueError("Raw CSV không có header")
            require_raw_columns(reader.fieldnames)
            for row_number, row in enumerate(reader, start=2):
                yield row_number, dict(row)

    def mapper(source):
        row_number, row = source
        for record in map_row(row, row_number=row_number):
            record_type = str(record["recordType"])
            if record_type == "VALID":
                key = f"0|{record['key']}"
            elif record_type == "REJECTED":
                key = f"1|{row_number:012d}"
            else:
                key = f"2|{record['key']}"
            yield key, record

    def combiner(_key, values):
        passthrough = []
        count = 0
        for value in values:
            if value["recordType"] == "ERROR_COUNTER":
                count += int(value["count"])
            else:
                passthrough.append(value)
        yield from passthrough
        if count:
            yield {"recordType": "ERROR_COUNTER", "count": count}

    def reducer(_key, values):
        group = iter(values)
        first = next(group)
        record_type = first["recordType"]
        if record_type == "VALID":
            yield ("VALID", dict(first["row"]))
            for duplicate in group:
                reason = "duplicate customerID"
                yield (
                    "REJECTED",
                    {
                        "rowNumber": int(duplicate["rowNumber"]),
                        "customerID": str(duplicate["key"]),
                        "errorReason": reason,
                        "rawRecord": dict(
                            duplicate.get("rawRecord") or duplicate["row"]
                        ),
                    },
                )
                yield ("ERROR_COUNTER", (reason, 1))
        elif record_type == "REJECTED":
            yield ("REJECTED", first)
            yield from (("REJECTED", value) for value in group)
        elif record_type == "ERROR_COUNTER":
            total = int(first["count"]) + sum(
                int(value["count"]) for value in group
            )
            yield ("ERROR_COUNTER", (str(first.get("key") or _key[2:]), total))
        else:
            raise ValueError(f"Record type không hỗ trợ: {record_type!r}")

    valid_output: list[dict[str, Any]] = []
    rejected_output: list[dict[str, Any]] = []
    error_counts: dict[str, int] = {}

    def collect(output):
        kind, value = output
        if kind == "VALID":
            valid_output.append(value)
        elif kind == "REJECTED":
            rejected_output.append(value)
        else:
            reason, count = value
            error_counts[reason] = error_counts.get(reason, 0) + int(count)

    execution = run_local_mapreduce(
        input_records(),
        mapper=mapper,
        combiner=combiner,
        reducer=reducer,
        output_writer=collect,
        config=execution_config,
    )
    input_rows = int(execution.counters["inputRecords"])
    processed_at = utc_now_iso()
    rejected_for_csv = [
        {
            "runId": run_id,
            "processedAt": processed_at,
            "sourceFile": input_csv.name,
            "rowNumber": record["rowNumber"],
            "customerID": record.get("customerID", ""),
            "errorReason": record["errorReason"],
            "rawRecord": json.dumps(
                record.get("rawRecord", {}), ensure_ascii=False, sort_keys=True
            ),
        }
        for record in rejected_output
    ]

    valid_rows = len(valid_output)
    invalid_rows = len(rejected_output)
    if input_rows != valid_rows + invalid_rows:
        raise RuntimeError(
            "JT-A1 counters không khớp: "
            f"input={input_rows}, valid={valid_rows}, invalid={invalid_rows}"
        )

    output_dir.mkdir(parents=True)
    write_csv_atomic(output_dir / "valid.csv", valid_output, RAW_COLUMNS)
    write_csv_atomic(
        output_dir / "rejected.csv", rejected_for_csv, REJECTED_COLUMNS
    )
    write_json_atomic(output_dir / "a1_counters.json", error_counts)
    manifest: dict[str, Any] = {
        "jobId": f"JT-A1-{run_id}",
        "jobName": "JT-A1 Validate and Clean",
        "status": "SUCCESS",
        "runId": run_id,
        "processedAt": processed_at,
        "inputPath": str(input_csv.resolve()),
        "sourceFile": input_csv.name,
        "inputRows": input_rows,
        "validRows": valid_rows,
        "invalidRows": invalid_rows,
        "errorCounts": dict(sorted(error_counts.items())),
        "localMapReduceCounters": execution.counters,
        "outputs": {
            "valid": str((output_dir / "valid.csv").resolve()),
            "rejected": str((output_dir / "rejected.csv").resolve()),
            "counters": str((output_dir / "a1_counters.json").resolve()),
        },
    }
    write_json_atomic(output_dir / "manifest.json", manifest)
    (output_dir / "_SUCCESS").touch()
    return manifest


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Chạy logical job JT-A1.")
    parser.add_argument("--input", required=True, type=Path)
    parser.add_argument("--output-dir", required=True, type=Path)
    parser.add_argument("--run-id", required=True)
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    manifest = run_a1(args.input, args.output_dir, run_id=args.run_id)
    json.dump(manifest, sys.stdout, ensure_ascii=False, indent=2)
    sys.stdout.write("\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
