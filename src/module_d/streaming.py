from __future__ import annotations

import argparse
import csv
import sys
from collections import defaultdict
from typing import Any, TextIO

from src.common.constants import PREDICTION_DETAIL_COLUMNS
from src.common.streaming_protocol import decode_record, write_record
from src.module_d.jobs.jt_d1_evaluation.mapper import evaluate_prediction
from src.module_d.jobs.jt_d1_evaluation.reducer import build_evaluation_report
from src.module_d.jobs.jt_d2_service_statistics.mapper import service_records
from src.module_d.jobs.jt_d2_service_statistics.reducer import build_service_statistics
from src.module_d.jobs.jt_d3_segment_statistics.mapper import segment_records
from src.module_d.jobs.jt_d3_segment_statistics.reducer import build_segment_statistics
from src.module_d.jobs.jt_d4_final_report.reducer import join_reports


def _detail_rows(stream: TextIO):
    """Doc prediction_detail theo schema co san, bo qua header neu gap."""

    for line in stream:
        if not line.strip():
            continue
        values = next(csv.reader([line.rstrip("\r\n")]))
        if values == PREDICTION_DETAIL_COLUMNS:
            continue
        yield {
            column: values[index] if index < len(values) else ""
            for index, column in enumerate(PREDICTION_DETAIL_COLUMNS)
        }


def run_d1_mapper(input_stream: TextIO, output_stream: TextIO | None = None) -> None:
    target = output_stream or sys.stdout
    for row in _detail_rows(input_stream):
        outcome = evaluate_prediction(row)
        key = f"0|{outcome['outcome']}"
        write_record(key, outcome, stream=target)


def run_d1_reducer(input_stream: TextIO, output_stream: TextIO | None = None) -> None:
    target = output_stream or sys.stdout
    records: list[dict[str, Any]] = []
    run_id = ""
    model_version = ""
    for line in input_stream:
        if not line.strip():
            continue
        _, payload = decode_record(line)
        records.append(payload)
        run_id = run_id or str(payload.get("runId", ""))
        model_version = model_version or str(payload.get("modelVersion", ""))
    report = build_evaluation_report(
        records,
        run_id=run_id,
        model_version=model_version,
    )
    write_record("EVALUATION", report, stream=target)


def run_d2_mapper(input_stream: TextIO, output_stream: TextIO | None = None) -> None:
    target = output_stream or sys.stdout
    for row in _detail_rows(input_stream):
        metadata = {
            "runId": str(row.get("runId", "")),
            "modelVersion": str(row.get("modelVersion", "")),
        }
        for record in service_records(row):
            write_record(metadata["runId"], {**metadata, **record}, stream=target)


def run_d2_reducer(input_stream: TextIO, output_stream: TextIO | None = None) -> None:
    target = output_stream or sys.stdout
    grouped: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for line in input_stream:
        if not line.strip():
            continue
        key, payload = decode_record(line)
        grouped[key].append(payload)
    for run_id, payloads in sorted(grouped.items()):
        model_versions = {str(item.get("modelVersion", "")) for item in payloads}
        if len(model_versions) != 1:
            raise ValueError("D2 co nhieu modelVersion")
        report = build_service_statistics(
            payloads,
            run_id=run_id,
            model_version=next(iter(model_versions)),
        )
        write_record("SERVICE", report, stream=target)


def run_d3_mapper(input_stream: TextIO, output_stream: TextIO | None = None) -> None:
    target = output_stream or sys.stdout
    for row in _detail_rows(input_stream):
        metadata = {
            "runId": str(row.get("runId", "")),
            "modelVersion": str(row.get("modelVersion", "")),
        }
        for record in segment_records(row):
            write_record(metadata["runId"], {**metadata, **record}, stream=target)


def run_d3_reducer(input_stream: TextIO, output_stream: TextIO | None = None) -> None:
    target = output_stream or sys.stdout
    grouped: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for line in input_stream:
        if not line.strip():
            continue
        key, payload = decode_record(line)
        grouped[key].append(payload)
    for run_id, payloads in sorted(grouped.items()):
        model_versions = {str(item.get("modelVersion", "")) for item in payloads}
        if len(model_versions) != 1:
            raise ValueError("D3 co nhieu modelVersion")
        report = build_segment_statistics(
            payloads,
            run_id=run_id,
            model_version=next(iter(model_versions)),
        )
        write_record("SEGMENT", report, stream=target)


def run_d4_mapper(input_stream: TextIO, output_stream: TextIO | None = None) -> None:
    target = output_stream or sys.stdout
    for line in input_stream:
        if not line.strip():
            continue
        source, report = decode_record(line)
        run_id = str(report.get("runId", ""))
        write_record(run_id, {"source": source, "report": report}, stream=target)


def run_d4_reducer(
    input_stream: TextIO,
    output_stream: TextIO | None = None,
    *,
    model_version: str,
) -> None:
    target = output_stream or sys.stdout
    grouped: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for line in input_stream:
        if not line.strip():
            continue
        run_id, payload = decode_record(line)
        grouped[run_id].append(payload)
    for run_id, records in sorted(grouped.items()):
        report = join_reports(records, run_id=run_id, model_version=model_version)
        write_record("FINAL", report, stream=target)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Hadoop Streaming adapters cho Module D")
    parser.add_argument(
        "stage",
        choices=(
            "d1-mapper",
            "d1-reducer",
            "d2-mapper",
            "d2-reducer",
            "d3-mapper",
            "d3-reducer",
            "d4-mapper",
            "d4-reducer",
        ),
    )
    parser.add_argument("--model-version")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    if args.stage == "d1-mapper":
        run_d1_mapper(sys.stdin)
    elif args.stage == "d1-reducer":
        run_d1_reducer(sys.stdin)
    elif args.stage == "d2-mapper":
        run_d2_mapper(sys.stdin)
    elif args.stage == "d2-reducer":
        run_d2_reducer(sys.stdin)
    elif args.stage == "d3-mapper":
        run_d3_mapper(sys.stdin)
    elif args.stage == "d3-reducer":
        run_d3_reducer(sys.stdin)
    elif args.stage == "d4-mapper":
        run_d4_mapper(sys.stdin)
    elif args.stage == "d4-reducer":
        if not args.model_version:
            raise SystemExit("d4-reducer can --model-version")
        run_d4_reducer(sys.stdin, model_version=args.model_version)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
