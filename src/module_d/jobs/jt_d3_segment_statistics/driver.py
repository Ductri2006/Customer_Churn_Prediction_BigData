from __future__ import annotations

import argparse
import csv
import json
import sys
from pathlib import Path
from typing import Any

from src.common.io_utils import validate_identifier, write_json_atomic
from src.execution import LocalMapReduceConfig, run_local_mapreduce
from src.module_d.jobs.jt_d3_segment_statistics.mapper import segment_records
from src.module_d.jobs.jt_d3_segment_statistics.reducer import (
    build_segment_statistics,
)


def run_d3(
    prediction_csv: Path,
    output_dir: Path,
    *,
    run_id: str,
    model_version: str,
    execution_config: LocalMapReduceConfig | None = None,
) -> dict[str, Any]:
    """Chay local JT-D3 tren prediction_detail.csv."""

    validate_identifier(run_id, "run_id")
    validate_identifier(model_version, "model_version")
    if output_dir.exists():
        raise FileExistsError(f"JT-D3 output da ton tai: {output_dir}")
    def inputs():
        with prediction_csv.open("r", encoding="utf-8-sig", newline="") as handle:
            for row in csv.DictReader(handle):
                if str(row.get("runId", run_id)) != run_id:
                    raise ValueError("prediction_detail co runId khac yeu cau")
                if str(row.get("modelVersion", model_version)) != model_version:
                    raise ValueError("prediction_detail co modelVersion khac yeu cau")
                yield row

    def mapper(row):
        for record in segment_records(row):
            yield f"{record['dimension']}\u001f{record['segment']}", record

    def aggregate(_key, values):
        group = iter(values)
        first = dict(next(group))
        for value in group:
            first["total"] += int(value["total"])
            first["churn"] += int(value["churn"])
        yield first

    records: list[dict[str, Any]] = []
    execution = run_local_mapreduce(
        inputs(), mapper=mapper, combiner=aggregate, reducer=aggregate,
        output_writer=records.append, config=execution_config
    )
    input_rows = int(execution.counters["inputRecords"])
    report = build_segment_statistics(
        records,
        run_id=run_id,
        model_version=model_version,
    )
    output_dir.mkdir(parents=True)
    write_json_atomic(output_dir / "segment_statistics.json", report)
    manifest = {
        "jobId": f"JT-D3-{run_id}",
        "jobName": "JT-D3 Segment Statistics",
        "status": "SUCCESS",
        "runId": run_id,
        "modelVersion": model_version,
        "inputRows": input_rows,
        "localMapReduceCounters": execution.counters,
        "output": str((output_dir / "segment_statistics.json").resolve()),
    }
    write_json_atomic(output_dir / "manifest.json", manifest)
    (output_dir / "_SUCCESS").touch()
    return report


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Chay JT-D3 Segment Statistics")
    parser.add_argument("--input", required=True, type=Path)
    parser.add_argument("--output-dir", required=True, type=Path)
    parser.add_argument("--run-id", required=True)
    parser.add_argument("--model-version", required=True)
    args = parser.parse_args(argv)
    report = run_d3(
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
