from __future__ import annotations

import argparse
import csv
import json
import sys
from pathlib import Path
from typing import Any

from src.common.io_utils import validate_identifier, write_json_atomic
from src.module_d.jobs.jt_d2_service_statistics.mapper import service_records
from src.module_d.jobs.jt_d2_service_statistics.reducer import (
    build_service_statistics,
)


def run_d2(
    prediction_csv: Path,
    output_dir: Path,
    *,
    run_id: str,
    model_version: str,
) -> dict[str, Any]:
    """Chay local JT-D2 tren prediction_detail.csv."""

    validate_identifier(run_id, "run_id")
    validate_identifier(model_version, "model_version")
    if output_dir.exists():
        raise FileExistsError(f"JT-D2 output da ton tai: {output_dir}")
    records: list[dict[str, Any]] = []
    with prediction_csv.open("r", encoding="utf-8-sig", newline="") as handle:
        for row in csv.DictReader(handle):
            if str(row.get("runId", run_id)) != run_id:
                raise ValueError("prediction_detail co runId khac yeu cau")
            if str(row.get("modelVersion", model_version)) != model_version:
                raise ValueError("prediction_detail co modelVersion khac yeu cau")
            records.extend(service_records(row))
    report = build_service_statistics(
        records,
        run_id=run_id,
        model_version=model_version,
    )
    output_dir.mkdir(parents=True)
    write_json_atomic(output_dir / "service_statistics.json", report)
    manifest = {
        "jobId": f"JT-D2-{run_id}",
        "jobName": "JT-D2 Service Statistics",
        "status": "SUCCESS",
        "runId": run_id,
        "modelVersion": model_version,
        "inputRows": len(records) // 3,
        "output": str((output_dir / "service_statistics.json").resolve()),
    }
    write_json_atomic(output_dir / "manifest.json", manifest)
    (output_dir / "_SUCCESS").touch()
    return report


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Chay JT-D2 Service Statistics")
    parser.add_argument("--input", required=True, type=Path)
    parser.add_argument("--output-dir", required=True, type=Path)
    parser.add_argument("--run-id", required=True)
    parser.add_argument("--model-version", required=True)
    args = parser.parse_args(argv)
    report = run_d2(
        args.input,
        args.output_dir,
        run_id=args.run_id,
        model_version=args.model_version,
    )
    json.dump(report, sys.stdout, ensure_ascii=False, indent=2)
    sys.stdout.write("\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
