from __future__ import annotations

import argparse
import csv
import json
import sys
from collections import defaultdict
from pathlib import Path
from typing import Any, TextIO

from src.common.constants import RAW_COLUMNS
from src.common.io_utils import validate_identifier, write_csv_atomic, write_json_atomic
from src.common.streaming_protocol import decode_record
from src.common.time_utils import utc_now_iso
from src.module_a.jobs.jt_a1_validate_clean.driver import REJECTED_COLUMNS


def _records(stream: TextIO):
    for line in stream:
        if line.strip():
            yield decode_record(line)


def publish_a1_records(
    tagged_stream: TextIO,
    input_csv: Path,
    output_dir: Path,
    *,
    run_id: str,
) -> dict[str, Any]:
    """Chuyen output tagged cua Hadoop A1 thanh CSV/JSON de doc."""

    validate_identifier(run_id, "run_id")
    if output_dir.exists():
        raise FileExistsError(f"A1 publish output da ton tai: {output_dir}")
    with input_csv.open("r", encoding="utf-8-sig", newline="") as handle:
        input_rows = sum(1 for _ in csv.DictReader(handle))

    valid_rows: list[dict[str, Any]] = []
    rejected: list[dict[str, Any]] = []
    error_counts: dict[str, int] = defaultdict(int)
    for tag, payload in _records(tagged_stream):
        if tag == "VALID":
            valid_rows.append(dict(payload["row"]))
        elif tag == "REJECTED":
            rejected.append(payload)
        elif tag == "ERROR_COUNTER":
            error_counts[str(payload["key"])] += int(payload["count"])
        else:
            raise ValueError(f"A1 tagged record khong ho tro: {tag!r}")

    invalid_rows = len(rejected)
    if input_rows != len(valid_rows) + invalid_rows:
        raise RuntimeError("A1 Hadoop counters khong doi soat voi raw CSV")
    processed_at = utc_now_iso()
    rejected_rows = [
        {
            "runId": run_id,
            "processedAt": processed_at,
            "sourceFile": input_csv.name,
            "rowNumber": item.get("rowNumber", ""),
            "customerID": item.get("customerID", ""),
            "errorReason": item.get("errorReason", "unknown"),
            "rawRecord": json.dumps(
                item.get("rawRecord", {}), ensure_ascii=False, sort_keys=True
            ),
        }
        for item in rejected
    ]

    output_dir.mkdir(parents=True)
    write_csv_atomic(output_dir / "valid.csv", valid_rows, RAW_COLUMNS)
    write_csv_atomic(output_dir / "rejected.csv", rejected_rows, REJECTED_COLUMNS)
    write_json_atomic(output_dir / "a1_counters.json", dict(sorted(error_counts.items())))
    manifest: dict[str, Any] = {
        "jobId": f"JT-A1-{run_id}",
        "jobName": "JT-A1 Validate and Clean (Hadoop Streaming)",
        "status": "SUCCESS",
        "executionMode": "HADOOP_STREAMING",
        "runId": run_id,
        "processedAt": processed_at,
        "inputPath": str(input_csv.resolve()),
        "sourceFile": input_csv.name,
        "inputRows": input_rows,
        "validRows": len(valid_rows),
        "invalidRows": invalid_rows,
        "errorCounts": dict(sorted(error_counts.items())),
    }
    write_json_atomic(output_dir / "manifest.json", manifest)
    (output_dir / "_SUCCESS").touch()
    return manifest


def publish_a2_records(
    tagged_stream: TextIO,
    output_dir: Path,
    *,
    run_id: str,
    input_rows: int,
    test_percentage: int = 20,
) -> dict[str, Any]:
    """Chuyen output tagged cua Hadoop A2 thanh train.csv va test.csv."""

    validate_identifier(run_id, "run_id")
    if output_dir.exists():
        raise FileExistsError(f"A2 publish output da ton tai: {output_dir}")
    train_rows: list[dict[str, Any]] = []
    test_rows: list[dict[str, Any]] = []
    duplicate_count = 0
    for tag, payload in _records(tagged_stream):
        if tag == "TRAIN":
            train_rows.append(dict(payload["row"]))
        elif tag == "TEST":
            test_rows.append(dict(payload["row"]))
        elif tag == "DUPLICATE_COUNTER":
            duplicate_count += int(payload.get("count", 0))
        else:
            raise ValueError(f"A2 tagged record khong ho tro: {tag!r}")
    valid_rows = len(train_rows) + len(test_rows)
    if input_rows != valid_rows + duplicate_count:
        raise RuntimeError("A2 Hadoop counters khong doi soat voi valid input")

    processed_at = utc_now_iso()
    split_manifest = {
        "runId": run_id,
        "processedAt": processed_at,
        "hashAlgorithm": "SHA256(customerID) % 100",
        "testRule": f"bucket < {test_percentage}",
        "testPercentage": test_percentage,
        "inputRows": input_rows,
        "validRows": valid_rows,
        "trainRows": len(train_rows),
        "testRows": len(test_rows),
        "duplicateCount": duplicate_count,
    }
    output_dir.mkdir(parents=True)
    write_csv_atomic(output_dir / "train.csv", train_rows, RAW_COLUMNS)
    write_csv_atomic(output_dir / "test.csv", test_rows, RAW_COLUMNS)
    write_json_atomic(output_dir / "split_manifest.json", split_manifest)
    manifest: dict[str, Any] = {
        "jobId": f"JT-A2-{run_id}",
        "jobName": "JT-A2 Deterministic Split (Hadoop Streaming)",
        "status": "SUCCESS",
        "executionMode": "HADOOP_STREAMING",
        **split_manifest,
    }
    write_json_atomic(output_dir / "manifest.json", manifest)
    (output_dir / "_SUCCESS").touch()
    return manifest


def publish_a3_records(
    tagged_stream: TextIO,
    output_dir: Path,
    *,
    run_id: str,
) -> dict[str, Any]:
    """Publish QUALITY record do Hadoop A3 reducer tao ra."""

    validate_identifier(run_id, "run_id")
    if output_dir.exists():
        raise FileExistsError(f"A3 publish output da ton tai: {output_dir}")
    reports = [payload for tag, payload in _records(tagged_stream) if tag == "QUALITY"]
    if len(reports) != 1:
        raise RuntimeError(f"A3 can dung mot QUALITY record, nhan {len(reports)}")
    report = reports[0]
    if report.get("runId") != run_id:
        raise ValueError("A3 QUALITY record co runId khac yeu cau")
    output_dir.mkdir(parents=True)
    write_json_atomic(output_dir / "cleaning_report.json", report)
    write_json_atomic(
        output_dir / "manifest.json",
        {
            "jobId": f"JT-A3-{run_id}",
            "jobName": "JT-A3 Quality Report (Hadoop Streaming)",
            "status": "SUCCESS",
            "executionMode": "HADOOP_STREAMING",
            "runId": run_id,
            "output": str((output_dir / "cleaning_report.json").resolve()),
        },
    )
    (output_dir / "_SUCCESS").touch()
    return report


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Publish Hadoop output cua Module A")
    parser.add_argument("stage", choices=("a1", "a2", "a3"))
    parser.add_argument("--tagged", required=True, type=Path)
    parser.add_argument("--output-dir", required=True, type=Path)
    parser.add_argument("--run-id", required=True)
    parser.add_argument("--input-csv", type=Path)
    parser.add_argument("--input-rows", type=int)
    parser.add_argument("--test-percentage", type=int, default=20)
    args = parser.parse_args(argv)
    with args.tagged.open("r", encoding="utf-8") as stream:
        if args.stage == "a1":
            if args.input_csv is None:
                parser.error("a1 can --input-csv")
            result = publish_a1_records(
                stream, args.input_csv, args.output_dir, run_id=args.run_id
            )
        elif args.stage == "a2":
            if args.input_rows is None:
                parser.error("a2 can --input-rows")
            result = publish_a2_records(
                stream,
                args.output_dir,
                run_id=args.run_id,
                input_rows=args.input_rows,
                test_percentage=args.test_percentage,
            )
        else:
            result = publish_a3_records(
                stream, args.output_dir, run_id=args.run_id
            )
    json.dump(result, sys.stdout, ensure_ascii=False, indent=2)
    sys.stdout.write("\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
