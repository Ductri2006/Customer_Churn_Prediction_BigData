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
from src.module_a.jobs.jt_a1_validate_clean.combiner import combine_records
from src.module_a.jobs.jt_a1_validate_clean.mapper import map_row
from src.module_a.jobs.jt_a1_validate_clean.reducer import reduce_records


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
) -> dict[str, Any]:
    """Chạy local JT-A1 bằng đúng mapper/combiner/reducer dùng cho Hadoop."""

    validate_identifier(run_id, "run_id")
    if output_dir.exists():
        raise FileExistsError(f"JT-A1 output đã tồn tại: {output_dir}")

    mapped: list[dict[str, Any]] = []
    input_rows = 0
    with input_csv.open("r", encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle)
        if reader.fieldnames is None:
            raise ValueError("Raw CSV không có header")
        require_raw_columns(reader.fieldnames)
        for row_number, row in enumerate(reader, start=2):
            input_rows += 1
            mapped.extend(map_row(row, row_number=row_number))

    result = reduce_records(combine_records(mapped))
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
        for record in result.rejected_rows
    ]

    valid_rows = len(result.valid_rows)
    invalid_rows = len(result.rejected_rows)
    if input_rows != valid_rows + invalid_rows:
        raise RuntimeError(
            "JT-A1 counters không khớp: "
            f"input={input_rows}, valid={valid_rows}, invalid={invalid_rows}"
        )

    output_dir.mkdir(parents=True)
    write_csv_atomic(output_dir / "valid.csv", result.valid_rows, RAW_COLUMNS)
    write_csv_atomic(
        output_dir / "rejected.csv", rejected_for_csv, REJECTED_COLUMNS
    )
    write_json_atomic(output_dir / "a1_counters.json", result.error_counts)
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
        "errorCounts": result.error_counts,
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
