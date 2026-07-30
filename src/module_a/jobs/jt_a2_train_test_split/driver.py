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
from src.module_a.jobs.jt_a2_train_test_split.mapper import map_row
from src.module_a.jobs.jt_a2_train_test_split.reducer import reduce_split_records


def run_a2(
    valid_csv: Path,
    output_dir: Path,
    *,
    run_id: str,
    test_percentage: int = 20,
) -> dict[str, Any]:
    """Chạy local JT-A2 và ghi TRAIN/TEST cùng manifest có hash rule."""

    validate_identifier(run_id, "run_id")
    if output_dir.exists():
        raise FileExistsError(f"JT-A2 output đã tồn tại: {output_dir}")
    records: list[dict[str, Any]] = []
    input_rows = 0
    with valid_csv.open("r", encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle)
        if reader.fieldnames is None:
            raise ValueError("VALID CSV không có header")
        require_raw_columns(reader.fieldnames)
        for row in reader:
            input_rows += 1
            records.append(map_row(row, test_percentage=test_percentage))

    result = reduce_split_records(records)
    train_rows = len(result.train_rows)
    test_rows = len(result.test_rows)
    valid_rows = train_rows + test_rows
    processed_at = utc_now_iso()

    output_dir.mkdir(parents=True)
    write_csv_atomic(output_dir / "train.csv", result.train_rows, RAW_COLUMNS)
    write_csv_atomic(output_dir / "test.csv", result.test_rows, RAW_COLUMNS)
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
        "duplicateCount": result.duplicate_count,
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
