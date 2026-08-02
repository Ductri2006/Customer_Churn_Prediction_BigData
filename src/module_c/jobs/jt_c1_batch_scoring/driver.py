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
from src.execution import LocalMapReduceConfig, run_local_mapreduce
from src.module_c.jobs.jt_c1_batch_scoring.combiner import combine_reject_reasons
from src.module_c.jobs.jt_c1_batch_scoring.mapper import (
    attach_probability,
    prepare_row,
    rejected_record,
)


def run_c1(
    input_csv: Path,
    model_artifact: Path,
    output_dir: Path,
    *,
    run_id: str,
    expected_model_version: str | None = None,
    execution_config: LocalMapReduceConfig | None = None,
) -> dict[str, Any]:
    validate_identifier(run_id, "run_id")
    pipeline, metadata = load_model_artifact(
        model_artifact,
        expected_model_version=expected_model_version,
    )
    processed_at = utc_now_iso()
    source_file = input_csv.name
    input_path = str(input_csv.resolve())

    chunk_size = 2048

    def scored_inputs():
        prepared_batch: list[dict[str, Any]] = []
        feature_batch: list[dict[str, Any]] = []
        raw_batch: list[dict[str, Any]] = []

        def flush_batch():
            if not prepared_batch:
                return []
            frame = pd.DataFrame.from_records(feature_batch, columns=FEATURE_COLUMNS)
            probabilities = pipeline.predict_proba(frame)[:, 1]
            output = [
                {
                    "kind": "SCORED",
                    "scored": attach_probability(prepared, float(probability)),
                    "raw": raw,
                }
                for prepared, probability, raw in zip(
                    prepared_batch, probabilities, raw_batch, strict=True
                )
            ]
            prepared_batch.clear()
            feature_batch.clear()
            raw_batch.clear()
            return output

        with input_csv.open("r", encoding="utf-8-sig", newline="") as handle:
            reader = csv.DictReader(handle)
            if reader.fieldnames is None:
                raise ValueError("Batch CSV has no header")
            require_columns(reader.fieldnames, BATCH_REQUIRED_COLUMNS, "Batch CSV")
            for row_number, source in enumerate(reader, start=2):
                row = dict(source)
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
                    prepared_batch.append(prepared)
                    feature_batch.append(features)
                    raw_batch.append(row)
                    if len(prepared_batch) >= chunk_size:
                        yield from flush_batch()
                except (ContractError, TypeError, ValueError) as exc:
                    yield {
                        "kind": "REJECTED",
                        "rejection": rejected_record(
                            row,
                            reason=str(exc),
                            run_id=run_id,
                            model_version=metadata["modelVersion"],
                            processed_at=processed_at,
                            source_file=source_file,
                            row_number=row_number,
                        ),
                    }
            yield from flush_batch()

    def mapper(record):
        if record["kind"] == "SCORED":
            yield f"0|{record['scored']['customerID']}", record
        else:
            rejection = record["rejection"]
            yield f"1|{int(rejection['rowNumber']):012d}", record

    def reducer(_key, values):
        group = iter(values)
        first = next(group)
        if first["kind"] == "REJECTED":
            yield ("REJECTED", first["rejection"])
            yield from (("REJECTED", value["rejection"]) for value in group)
            return
        accepted = dict(first["scored"])
        accepted.pop("_rowNumber", None)
        yield ("SCORED", accepted)
        for duplicate in group:
            yield (
                "REJECTED",
                rejected_record(
                    duplicate["raw"],
                    reason="duplicate customerID in batch",
                    run_id=run_id,
                    model_version=metadata["modelVersion"],
                    processed_at=processed_at,
                    source_file=source_file,
                    row_number=int(duplicate["scored"]["_rowNumber"]),
                ),
            )

    scored: list[dict[str, Any]] = []
    rejected: list[dict[str, Any]] = []

    def collect(output):
        kind, value = output
        (scored if kind == "SCORED" else rejected).append(value)

    execution = run_local_mapreduce(
        scored_inputs(), mapper=mapper, reducer=reducer,
        output_writer=collect, config=execution_config
    )
    input_rows = int(execution.counters["inputRecords"])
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
        "localMapReduceCounters": execution.counters,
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
