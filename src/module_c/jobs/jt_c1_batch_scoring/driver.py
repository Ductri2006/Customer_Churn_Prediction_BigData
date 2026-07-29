from __future__ import annotations

import argparse
import csv
import json
import sys
from pathlib import Path
from typing import Any

import pandas as pd

from src.common.constants import (
    BATCH_REQUIRED_COLUMNS,
    FEATURE_COLUMNS,
    PREDICTION_DETAIL_COLUMNS,
    REJECTED_COLUMNS,
)
from src.common.contracts import require_columns
from src.common.exceptions import ContractError
from src.common.io_utils import validate_identifier, write_csv_atomic, write_json_atomic
from src.common.model_artifact import load_model_artifact
from src.common.time_utils import utc_now_iso
from src.module_c.jobs.jt_c1_batch_scoring.combiner import combine_reject_reasons
from src.module_c.jobs.jt_c1_batch_scoring.mapper import (
    attach_probability,
    prepare_row,
    rejected_record,
)
from src.module_c.jobs.jt_c1_batch_scoring.reducer import deduplicate_scored_rows


def run_c1(
    input_csv: Path,
    model_artifact: Path,
    output_dir: Path,
    *,
    run_id: str,
    expected_model_version: str | None = None,
) -> dict[str, Any]:
    validate_identifier(run_id, "run_id")
    pipeline, metadata = load_model_artifact(
        model_artifact,
        expected_model_version=expected_model_version,
    )
    processed_at = utc_now_iso()
    source_file = input_csv.name
    input_path = str(input_csv.resolve())

    prepared_rows: list[dict[str, Any]] = []
    prepared_features: list[dict[str, Any]] = []
    rejected: list[dict[str, Any]] = []
    original_rows: dict[int, dict[str, Any]] = {}
    input_rows = 0
    with input_csv.open("r", encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle)
        if reader.fieldnames is None:
            raise ValueError("Batch CSV has no header")
        require_columns(reader.fieldnames, BATCH_REQUIRED_COLUMNS, "Batch CSV")
        for row_number, row in enumerate(reader, start=2):
            input_rows += 1
            original_rows[row_number] = dict(row)
            try:
                prepared, features = prepare_row(
                    row,
                    metadata=metadata,
                    run_id=run_id,
                    processed_at=processed_at,
                    source_file=source_file,
                    input_path=input_path,
                    row_number=row_number,
                )
                prepared_rows.append(prepared)
                prepared_features.append(features)
            except (ContractError, TypeError, ValueError) as exc:
                rejected.append(
                    rejected_record(
                        row,
                        reason=str(exc),
                        run_id=run_id,
                        model_version=metadata["modelVersion"],
                        processed_at=processed_at,
                        source_file=source_file,
                        row_number=row_number,
                    )
                )

    mapped_scored: list[dict[str, Any]] = []
    chunk_size = 2048
    for start in range(0, len(prepared_rows), chunk_size):
        stop = min(start + chunk_size, len(prepared_rows))
        feature_frame = pd.DataFrame.from_records(
            prepared_features[start:stop],
            columns=FEATURE_COLUMNS,
        )
        probabilities = pipeline.predict_proba(feature_frame)[:, 1]
        mapped_scored.extend(
            attach_probability(prepared, float(probability))
            for prepared, probability in zip(
                prepared_rows[start:stop],
                probabilities,
                strict=True,
            )
        )

    scored, duplicate_rejections = deduplicate_scored_rows(
        mapped_scored,
        original_rows=original_rows,
        run_id=run_id,
        model_version=metadata["modelVersion"],
        processed_at=processed_at,
        source_file=source_file,
    )
    rejected.extend(duplicate_rejections)
    reject_counts = combine_reject_reasons(rejected)

    output_dir.mkdir(parents=True, exist_ok=True)
    write_csv_atomic(
        output_dir / "scored_detail.csv",
        scored,
        PREDICTION_DETAIL_COLUMNS,
    )
    write_csv_atomic(
        output_dir / "prediction_rejected.csv",
        rejected,
        REJECTED_COLUMNS,
    )
    manifest: dict[str, Any] = {
        "jobId": f"JT-C1-{run_id}",
        "jobName": "JT-C1 Batch Scoring",
        "status": "SUCCESS",
        "runId": run_id,
        "modelVersion": metadata["modelVersion"],
        "threshold": float(metadata["threshold"]),
        "processedAt": processed_at,
        "inputPath": input_path,
        "modelPath": str(model_artifact.resolve()),
        "inputRows": input_rows,
        "scoredRows": len(scored),
        "rejectedRows": len(rejected),
        "rejectReasons": reject_counts,
        "outputs": {
            "scored": str((output_dir / "scored_detail.csv").resolve()),
            "rejected": str((output_dir / "prediction_rejected.csv").resolve()),
        },
    }
    if input_rows != len(scored) + len(rejected):
        raise RuntimeError("JT-C1 counters do not reconcile")
    write_json_atomic(output_dir / "manifest.json", manifest)
    (output_dir / "_SUCCESS").touch()
    return manifest


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Run logical job JT-C1.")
    parser.add_argument("--input", required=True, type=Path)
    parser.add_argument("--model", required=True, type=Path)
    parser.add_argument("--output-dir", required=True, type=Path)
    parser.add_argument("--run-id", required=True)
    parser.add_argument("--expected-model-version")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    manifest = run_c1(
        args.input,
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
