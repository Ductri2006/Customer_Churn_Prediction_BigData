from __future__ import annotations

import argparse
import csv
import json
import sys
from pathlib import Path
from typing import Any

from src.common.io_utils import validate_identifier, write_json_atomic
from src.execution import LocalMapReduceConfig, run_local_mapreduce
from src.module_d.jobs.jt_d1_evaluation.mapper import evaluate_prediction
from src.module_d.jobs.jt_d1_evaluation.reducer import build_evaluation_report


def run_d1(
    prediction_csv: Path,
    output_dir: Path,
    *,
    run_id: str,
    model_version: str,
    execution_config: LocalMapReduceConfig | None = None,
) -> dict[str, Any]:
    """Chay local JT-D1 tren prediction_detail.csv."""

    validate_identifier(run_id, "run_id")
    validate_identifier(model_version, "model_version")
    if output_dir.exists():
        raise FileExistsError(f"JT-D1 output da ton tai: {output_dir}")
    def inputs():
        with prediction_csv.open("r", encoding="utf-8-sig", newline="") as handle:
            for row in csv.DictReader(handle):
                if str(row.get("runId", run_id)) != run_id:
                    raise ValueError("prediction_detail co runId khac yeu cau")
                if str(row.get("modelVersion", model_version)) != model_version:
                    raise ValueError("prediction_detail co modelVersion khac yeu cau")
                yield row

    def mapper(row):
        record = evaluate_prediction(row)
        yield str(record["outcome"]), {"outcome": record["outcome"], "count": 1}

    def aggregate(key, values):
        yield {"outcome": key, "count": sum(int(v["count"]) for v in values)}

    records: list[dict[str, Any]] = []
    execution = run_local_mapreduce(
        inputs(), mapper=mapper, combiner=aggregate, reducer=aggregate,
        output_writer=records.append, config=execution_config
    )
    report = build_evaluation_report(
        records,
        run_id=run_id,
        model_version=model_version,
    )
    output_dir.mkdir(parents=True)
    write_json_atomic(output_dir / "evaluation.json", report)
    manifest = {
        "jobId": f"JT-D1-{run_id}",
        "jobName": "JT-D1 Evaluation",
        "status": "SUCCESS",
        "runId": run_id,
        "modelVersion": model_version,
        "inputRows": execution.counters["inputRecords"],
        "localMapReduceCounters": execution.counters,
        "output": str((output_dir / "evaluation.json").resolve()),
    }
    write_json_atomic(output_dir / "manifest.json", manifest)
    (output_dir / "_SUCCESS").touch()
    return report


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Chay JT-D1 Evaluation")
    parser.add_argument("--input", required=True, type=Path)
    parser.add_argument("--output-dir", required=True, type=Path)
    parser.add_argument("--run-id", required=True)
    parser.add_argument("--model-version", required=True)
    args = parser.parse_args(argv)
    report = run_d1(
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
