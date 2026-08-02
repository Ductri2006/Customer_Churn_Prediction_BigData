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
from src.module_a.jobs.jt_a2_train_test_split.mapper import map_row


def run_a2(
    valid_csv: Path,
    output_dir: Path,
    *,
    run_id: str,
    test_percentage: int = 20,
    execution_config: LocalMapReduceConfig | None = None,
) -> dict[str, Any]:
    """Chạy local JT-A2 và ghi TRAIN/TEST cùng manifest có hash rule."""

    validate_identifier(run_id, "run_id")
    if output_dir.exists():
        raise FileExistsError(f"JT-A2 output đã tồn tại: {output_dir}")
    def input_records():
        with valid_csv.open("r", encoding="utf-8-sig", newline="") as handle:
            reader = csv.DictReader(handle)
            if reader.fieldnames is None:
                raise ValueError("VALID CSV không có header")
            require_raw_columns(reader.fieldnames)
            yield from reader

    def mapper(row):
        record = map_row(row, test_percentage=test_percentage)
        yield str(record["key"]), record

    def reducer(_key, values):
        group = iter(values)
        first = next(group)
        yield (str(first["recordType"]), dict(first["row"]))
        for _duplicate in group:
            yield ("DUPLICATE", None)

    train_output: list[dict[str, Any]] = []
    test_output: list[dict[str, Any]] = []
    duplicate_count = 0

    def collect(output):
        nonlocal duplicate_count
        kind, value = output
        if kind == "TRAIN":
            train_output.append(value)
        elif kind == "TEST":
            test_output.append(value)
        else:
            duplicate_count += 1

    execution = run_local_mapreduce(
        input_records(),
        mapper=mapper,
        reducer=reducer,
        output_writer=collect,
        config=execution_config,
    )
    input_rows = int(execution.counters["inputRecords"])
    train_rows = len(train_output)
    test_rows = len(test_output)
    valid_rows = train_rows + test_rows
    processed_at = utc_now_iso()

    output_dir.mkdir(parents=True)
    write_csv_atomic(output_dir / "train.csv", train_output, RAW_COLUMNS)
    write_csv_atomic(output_dir / "test.csv", test_output, RAW_COLUMNS)
    split_manifest = {
        "runId": run_id,
        "processedAt": processed_at,
        "hashAlgorithm": "SHA256(customerID) % 100",
        "testRule": f"bucket < {test_percentage}",
        "testPercentage": test_percentage,
        "inputRows": input_rows,
        "validRows": valid_rows,
        "trainRows": train_rows,
        "testRows": test_rows,
        "duplicateCount": duplicate_count,
        "localMapReduceCounters": execution.counters,
    }
    write_json_atomic(output_dir / "split_manifest.json", split_manifest)
    manifest: dict[str, Any] = {
        "jobId": f"JT-A2-{run_id}",
        "jobName": "JT-A2 Deterministic Train Test Split",
        "status": "SUCCESS",
        **split_manifest,
        "inputPath": str(valid_csv.resolve()),
        "outputs": {
            "train": str((output_dir / "train.csv").resolve()),
            "test": str((output_dir / "test.csv").resolve()),
            "splitManifest": str(
                (output_dir / "split_manifest.json").resolve()
            ),
        },
    }
    write_json_atomic(output_dir / "manifest.json", manifest)
    (output_dir / "_SUCCESS").touch()
    return manifest


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Chạy logical job JT-A2.")
    parser.add_argument("--input", required=True, type=Path)
    parser.add_argument("--output-dir", required=True, type=Path)
    parser.add_argument("--run-id", required=True)
    parser.add_argument("--test-percentage", type=int, default=20)
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    manifest = run_a2(
        args.input,
        args.output_dir,
        run_id=args.run_id,
        test_percentage=args.test_percentage,
    )
    json.dump(manifest, sys.stdout, ensure_ascii=False, indent=2)
    sys.stdout.write("\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
