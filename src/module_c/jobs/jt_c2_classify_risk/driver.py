from __future__ import annotations

import argparse
import csv
import json
import sys
from pathlib import Path
from typing import Any

from src.common.constants import PREDICTION_DETAIL_COLUMNS
from src.common.exceptions import ContractError
from src.common.io_utils import validate_identifier, write_csv_atomic, write_json_atomic
from src.common.model_artifact import load_model_artifact
from src.common.time_utils import utc_now_iso
from src.execution import LocalMapReduceConfig, run_local_mapreduce
from src.module_c.jobs.jt_c2_classify_risk.combiner import combine_counts
from src.module_c.jobs.jt_c2_classify_risk.mapper import (
    classify_row,
    emit_counter_records,
)
from src.module_c.jobs.jt_c2_classify_risk.reducer import (
    reduce_classification_counts,
    reduce_risk_counts,
)


def run_c2(
    scored_csv: Path,
    model_artifact: Path,
    output_dir: Path,
    *,
    run_id: str,
    expected_model_version: str | None = None,
    execution_config: LocalMapReduceConfig | None = None,
) -> dict[str, Any]:
    validate_identifier(run_id, "run_id")
    if not (scored_csv.parent / "_SUCCESS").is_file():
        raise ContractError(
            f"JT-C2 input is not a committed JT-C1 output: {scored_csv.parent}"
        )
    _, metadata = load_model_artifact(
        model_artifact,
        expected_model_version=expected_model_version,
    )
    threshold = float(metadata["threshold"])
    model_version = str(metadata["modelVersion"])

    def inputs():
        with scored_csv.open("r", encoding="utf-8-sig", newline="") as handle:
            yield from csv.DictReader(handle)

    def mapper(row):
        detail = classify_row(
            row, threshold=threshold, run_id=run_id,
            model_version=model_version
        )
        yield f"DETAIL|{detail['customerID']}", {
            "kind": "DETAIL", "detail": detail
        }
        for record_type, label, count in emit_counter_records(detail):
            yield f"{record_type}|{label}", {
                "kind": record_type, "label": label, "count": count
            }

    def combiner(_key, values):
        group = iter(values)
        first = next(group)
        if first["kind"] == "DETAIL":
            yield first
            yield from group
        else:
            first["count"] = int(first["count"]) + sum(
                int(value["count"]) for value in group
            )
            yield first

    def reducer(_key, values):
        yield from combiner(_key, values)

    details: list[dict[str, Any]] = []
    emitted: list[tuple[str, str, int]] = []

    def collect(record):
        if record["kind"] == "DETAIL":
            details.append(record["detail"])
        else:
            emitted.append((record["kind"], record["label"], int(record["count"])))

    execution = run_local_mapreduce(
        inputs(), mapper=mapper, combiner=combiner, reducer=reducer,
        output_writer=collect, config=execution_config
    )
    combined = combine_counts(emitted)
    classifications = reduce_classification_counts(combined)
    risks = reduce_risk_counts(combined)
    if sum(classifications.values()) != len(details):
        raise RuntimeError("JT-C2 classification counters do not reconcile")
    if sum(risks.values()) != len(details):
        raise RuntimeError("JT-C2 risk counters do not reconcile")

    output_dir.mkdir(parents=True, exist_ok=True)
    write_csv_atomic(
        output_dir / "prediction_detail.csv",
        details,
        PREDICTION_DETAIL_COLUMNS,
    )
    classification_payload = {
        "runId": run_id,
        "modelVersion": model_version,
        "threshold": threshold,
        "counts": classifications,
    }
    risk_payload = {
        "runId": run_id,
        "modelVersion": model_version,
        "rules": {
            "HIGH": "probability >= 0.70",
            "MEDIUM": "0.40 <= probability < 0.70",
            "LOW": "probability < 0.40",
        },
        "counts": risks,
    }
    write_json_atomic(
        output_dir / "classification_counts.json",
        classification_payload,
    )
    write_json_atomic(output_dir / "risk_summary.json", risk_payload)
    manifest: dict[str, Any] = {
        "jobId": f"JT-C2-{run_id}",
        "jobName": "JT-C2 Classify and Risk Aggregation",
        "status": "SUCCESS",
        "runId": run_id,
        "modelVersion": model_version,
        "threshold": threshold,
        "processedAt": utc_now_iso(),
        "scoredRows": len(details),
        "classificationCounts": classifications,
        "riskCounts": risks,
        "localMapReduceCounters": execution.counters,
        "outputs": {
            "details": str((output_dir / "prediction_detail.csv").resolve()),
            "classificationCounts": str(
                (output_dir / "classification_counts.json").resolve()
            ),
            "riskSummary": str((output_dir / "risk_summary.json").resolve()),
        },
    }
    write_json_atomic(output_dir / "manifest.json", manifest)
    (output_dir / "_SUCCESS").touch()
    return manifest


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Run logical job JT-C2.")
    parser.add_argument("--scored", required=True, type=Path)
    parser.add_argument("--model", required=True, type=Path)
    parser.add_argument("--output-dir", required=True, type=Path)
    parser.add_argument("--run-id", required=True)
    parser.add_argument("--expected-model-version")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    manifest = run_c2(
        args.scored,
        args.model,
        args.output_dir,
        run_id=args.run_id,
        expected_model_version=args.expected_model_version,
    )
    json.dump(manifest, sys.stdout, ensure_ascii=False, indent=2)
    sys.stdout.write("\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
