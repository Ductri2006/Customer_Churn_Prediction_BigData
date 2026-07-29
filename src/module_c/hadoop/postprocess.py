from __future__ import annotations

import argparse
import json
import os
import tempfile
from collections import Counter
from pathlib import Path
from typing import Any

from src.common.constants import PREDICTION_DETAIL_COLUMNS, REJECTED_COLUMNS
from src.common.io_utils import validate_identifier, write_csv_atomic, write_json_atomic
from src.common.time_utils import utc_now_iso


def _tagged_records(path: Path) -> list[tuple[str, Any]]:
    records: list[tuple[str, Any]] = []
    input_paths = (
        sorted(candidate for candidate in path.glob("part-*") if candidate.is_file())
        if path.is_dir()
        else [path]
    )
    if not input_paths:
        raise ValueError(f"No Hadoop Streaming part files found in {path}")
    for input_path in input_paths:
        with input_path.open("r", encoding="utf-8", newline="") as handle:
            for line in handle:
                if not line.strip():
                    continue
                key, separator, raw_value = line.rstrip("\r\n").partition("\t")
                if not separator:
                    raise ValueError(
                        f"Malformed Hadoop Streaming output line: {line!r}"
                    )
                records.append((key, json.loads(raw_value)))
    return records


def _write_ndjson_atomic(path: Path, value: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, temporary_name = tempfile.mkstemp(
        prefix=f".{path.name}.", suffix=".tmp", dir=path.parent
    )
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as handle:
            handle.write(
                json.dumps(
                    value,
                    ensure_ascii=False,
                    sort_keys=True,
                    separators=(",", ":"),
                    allow_nan=False,
                )
            )
            handle.write("\n")
        os.replace(temporary_name, path)
    except BaseException:
        try:
            os.unlink(temporary_name)
        except FileNotFoundError:
            pass
        raise


def postprocess_c1(
    tagged_path: Path,
    output_dir: Path,
    *,
    run_id: str,
    model_version: str,
    threshold: float,
    input_path: str,
    model_path: str,
) -> dict[str, Any]:
    validate_identifier(run_id, "run_id")
    scored: list[dict[str, Any]] = []
    rejected: list[dict[str, Any]] = []
    input_rows = 0
    for key, value in _tagged_records(tagged_path):
        if key == "SCORED":
            scored.append(value)
        elif key == "REJECTED":
            rejected.append(value)
        elif key == "COUNTER":
            if value["name"] == "inputRows":
                input_rows += int(value["value"])
        else:
            raise ValueError(f"Unsupported JT-C1 output key: {key!r}")

    if input_rows != len(scored) + len(rejected):
        raise ValueError(
            "JT-C1 counters do not reconcile after Hadoop Streaming postprocess"
        )
    output_dir.mkdir(parents=True, exist_ok=True)
    write_csv_atomic(output_dir / "scored_detail.csv", scored, PREDICTION_DETAIL_COLUMNS)
    write_csv_atomic(
        output_dir / "prediction_rejected.csv", rejected, REJECTED_COLUMNS
    )
    processed_at = (
        str(scored[0]["processedAt"])
        if scored
        else str(rejected[0]["processedAt"])
        if rejected
        else utc_now_iso()
    )
    manifest: dict[str, Any] = {
        "jobId": f"JT-C1-{run_id}",
        "jobName": "JT-C1 Batch Scoring",
        "status": "SUCCESS",
        "executionMode": "HADOOP_STREAMING",
        "runId": run_id,
        "modelVersion": model_version,
        "threshold": float(threshold),
        "processedAt": processed_at,
        "inputPath": input_path,
        "modelPath": model_path,
        "inputRows": input_rows,
        "scoredRows": len(scored),
        "rejectedRows": len(rejected),
        "rejectReasons": dict(Counter(row["errorReason"] for row in rejected)),
        "outputs": {
            "scored": "stage/scored/scored_detail.csv",
            "rejected": "stage/scored/prediction_rejected.csv",
        },
    }
    write_json_atomic(output_dir / "manifest.json", manifest)
    _write_ndjson_atomic(output_dir / "manifest.ndjson", manifest)
    (output_dir / "_SUCCESS").touch()
    return manifest


def postprocess_c2(
    tagged_path: Path,
    output_dir: Path,
    *,
    run_id: str,
    model_version: str,
    threshold: float,
) -> dict[str, Any]:
    details: list[dict[str, Any]] = []
    classifications: Counter[str] = Counter()
    risks: Counter[str] = Counter()
    for key, value in _tagged_records(tagged_path):
        if key == "DETAIL":
            details.append(value)
        elif key == "RESULT":
            classifications[str(value["label"])] += int(value["count"])
        elif key == "RISK":
            risks[str(value["label"])] += int(value["count"])
        else:
            raise ValueError(f"Unsupported JT-C2 output key: {key!r}")

    expected_classifications = {"CHURN": 0, "STAY": 0}
    expected_classifications.update(classifications)
    expected_risks = {"HIGH": 0, "MEDIUM": 0, "LOW": 0}
    expected_risks.update(risks)
    if sum(expected_classifications.values()) != len(details):
        raise ValueError("JT-C2 classification counters do not reconcile")
    if sum(expected_risks.values()) != len(details):
        raise ValueError("JT-C2 risk counters do not reconcile")

    output_dir.mkdir(parents=True, exist_ok=True)
    write_csv_atomic(output_dir / "prediction_detail.csv", details, PREDICTION_DETAIL_COLUMNS)
    write_json_atomic(
        output_dir / "classification_counts.json",
        {
            "runId": run_id,
            "modelVersion": model_version,
            "threshold": float(threshold),
            "counts": expected_classifications,
        },
    )
    write_json_atomic(
        output_dir / "risk_summary.json",
        {
            "runId": run_id,
            "modelVersion": model_version,
            "rules": {
                "HIGH": "probability >= 0.70",
                "MEDIUM": "0.40 <= probability < 0.70",
                "LOW": "probability < 0.40",
            },
            "counts": expected_risks,
        },
    )
    manifest = {
        "jobId": f"JT-C2-{run_id}",
        "jobName": "JT-C2 Classify and Risk Aggregation",
        "status": "SUCCESS",
        "executionMode": "HADOOP_STREAMING",
        "runId": run_id,
        "modelVersion": model_version,
        "threshold": float(threshold),
        "processedAt": utc_now_iso(),
        "scoredRows": len(details),
        "classificationCounts": expected_classifications,
        "riskCounts": expected_risks,
        "outputs": {
            "details": "details/prediction_detail.csv",
            "classificationCounts": "summary/classification_counts.json",
            "riskSummary": "summary/risk_summary.json",
        },
    }
    write_json_atomic(output_dir / "manifest.json", manifest)
    _write_ndjson_atomic(output_dir / "manifest.ndjson", manifest)
    (output_dir / "_SUCCESS").touch()
    return manifest


def postprocess_c3(tagged_path: Path, output_dir: Path, *, run_id: str) -> dict[str, Any]:
    summaries = [value for key, value in _tagged_records(tagged_path) if key == "SUMMARY"]
    if len(summaries) != 1:
        raise ValueError("JT-C3 Hadoop output must contain exactly one SUMMARY")
    summary = summaries[0]
    if summary["runId"] != run_id:
        raise ValueError("JT-C3 summary runId mismatch")
    summary["outputs"] = {
        "details": "details/prediction_detail.csv",
        "summary": "summary/prediction_summary.json",
        "rejected": "rejected/prediction_rejected.csv",
    }
    output_dir.mkdir(parents=True, exist_ok=True)
    write_json_atomic(output_dir / "prediction_summary.json", summary)
    manifest = {
        "jobId": f"JT-C3-{run_id}",
        "jobName": "JT-C3 Run Summary and Publish",
        "status": "SUCCESS",
        "executionMode": "HADOOP_STREAMING",
        "runId": run_id,
        "modelVersion": summary["modelVersion"],
        "processedAt": summary["processedAt"],
        "output": "summary/prediction_summary.json",
    }
    write_json_atomic(output_dir / "manifest.json", manifest)
    (output_dir / "_SUCCESS").touch()
    return summary


def main() -> int:
    parser = argparse.ArgumentParser(description="Postprocess Hadoop Streaming output.")
    subparsers = parser.add_subparsers(dest="job", required=True)

    c1 = subparsers.add_parser("c1")
    c1.add_argument("--tagged", required=True, type=Path)
    c1.add_argument("--output-dir", required=True, type=Path)
    c1.add_argument("--run-id", required=True)
    c1.add_argument("--model-version", required=True)
    c1.add_argument("--threshold", required=True, type=float)
    c1.add_argument("--input-path", required=True)
    c1.add_argument("--model-path", required=True)

    c2 = subparsers.add_parser("c2")
    c2.add_argument("--tagged", required=True, type=Path)
    c2.add_argument("--output-dir", required=True, type=Path)
    c2.add_argument("--run-id", required=True)
    c2.add_argument("--model-version", required=True)
    c2.add_argument("--threshold", required=True, type=float)

    c3 = subparsers.add_parser("c3")
    c3.add_argument("--tagged", required=True, type=Path)
    c3.add_argument("--output-dir", required=True, type=Path)
    c3.add_argument("--run-id", required=True)
    args = parser.parse_args()

    if args.job == "c1":
        postprocess_c1(
            args.tagged,
            args.output_dir,
            run_id=args.run_id,
            model_version=args.model_version,
            threshold=args.threshold,
            input_path=args.input_path,
            model_path=args.model_path,
        )
    elif args.job == "c2":
        postprocess_c2(
            args.tagged,
            args.output_dir,
            run_id=args.run_id,
            model_version=args.model_version,
            threshold=args.threshold,
        )
    else:
        postprocess_c3(args.tagged, args.output_dir, run_id=args.run_id)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
