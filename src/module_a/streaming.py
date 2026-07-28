from __future__ import annotations

import argparse
import csv
import os
import sys
from collections import defaultdict
from collections.abc import Iterable
from typing import Any, TextIO

from src.common.constants import RAW_COLUMNS
from src.common.streaming_protocol import decode_record, write_record
from src.module_a.jobs.jt_a1_validate_clean.combiner import combine_records
from src.module_a.jobs.jt_a1_validate_clean.mapper import map_row as a1_map_row
from src.module_a.jobs.jt_a1_validate_clean.reducer import reduce_records
from src.module_a.jobs.jt_a2_train_test_split.mapper import map_row as a2_map_row
from src.module_a.jobs.jt_a2_train_test_split.reducer import reduce_split_records
from src.module_a.jobs.jt_a3_quality_report.reducer import build_quality_report


def _row_number_start() -> int:
    """Lay offset Hadoop cung cap de so dong loi khong bi trung khi chia split."""

    try:
        return int(os.environ.get("mapreduce_map_input_start", "0")) + 2
    except ValueError:
        return 2


def _csv_rows(stream: TextIO) -> Iterable[tuple[int, dict[str, str]]]:
    """Doc tung dong CSV bang csv.reader, khong tach chuoi bang dau phay."""

    start = _row_number_start()
    for offset, line in enumerate(stream):
        if not line.strip():
            continue
        values = next(csv.reader([line.rstrip("\r\n")]))
        if values == RAW_COLUMNS:
            continue
        row = {
            column: values[index] if index < len(values) else ""
            for index, column in enumerate(RAW_COLUMNS)
        }
        yield start + offset, row


def run_a1_mapper(input_stream: TextIO, output_stream: TextIO | None = None) -> None:
    """Streaming mapper A1: CSV row -> VALID/REJECTED/ERROR_COUNTER."""

    target = output_stream or sys.stdout
    for row_number, row in _csv_rows(input_stream):
        for record in a1_map_row(row, row_number=row_number):
            record_type = str(record["recordType"])
            if record_type == "VALID":
                key = f"0|{record['key']}"
            elif record_type == "REJECTED":
                key = f"1|{record['rowNumber']:012d}"
            else:
                key = f"2|{record['key']}"
            write_record(key, record, stream=target)


def run_a1_combiner(input_stream: TextIO, output_stream: TextIO | None = None) -> None:
    """Streaming combiner A1: chi cong don counter, giu nguyen row."""

    target = output_stream or sys.stdout
    records_by_key: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for line in input_stream:
        if not line.strip():
            continue
        key, payload = decode_record(line)
        records_by_key[key].append(payload)
    for key in sorted(records_by_key):
        for record in combine_records(records_by_key[key]):
            write_record(key, record, stream=target)


def run_a1_reducer(input_stream: TextIO, output_stream: TextIO | None = None) -> None:
    """Streaming reducer A1: phat hien ID trung va phat tagged records."""

    target = output_stream or sys.stdout
    grouped: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for line in input_stream:
        if not line.strip():
            continue
        key, payload = decode_record(line)
        grouped[key].append(payload)

    for key in sorted(grouped):
        prefix = key.split("|", 1)[0]
        if prefix == "0":
            result = reduce_records(grouped[key])
            for row in result.valid_rows:
                write_record("VALID", {"recordType": "VALID", "row": row}, stream=target)
            for rejected in result.rejected_rows:
                write_record("REJECTED", rejected, stream=target)
            for reason, count in result.error_counts.items():
                write_record(
                    "ERROR_COUNTER",
                    {"recordType": "ERROR_COUNTER", "key": reason, "count": count},
                    stream=target,
                )
        elif prefix == "1":
            for record in grouped[key]:
                write_record("REJECTED", record, stream=target)
        elif prefix == "2":
            count = sum(int(record.get("count", 0)) for record in grouped[key])
            reason = grouped[key][0]["key"]
            write_record(
                "ERROR_COUNTER",
                {"recordType": "ERROR_COUNTER", "key": reason, "count": count},
                stream=target,
            )
        else:
            raise ValueError(f"A1 reducer key khong hop le: {key!r}")


def run_a2_mapper(
    input_stream: TextIO,
    output_stream: TextIO | None = None,
    *,
    test_percentage: int = 20,
) -> None:
    """Streaming mapper A2: valid.csv -> TRAIN hoac TEST theo SHA256."""

    target = output_stream or sys.stdout
    for _, row in _csv_rows(input_stream):
        record = a2_map_row(row, test_percentage=test_percentage)
        key = f"{'0' if record['recordType'] == 'TRAIN' else '1'}|{record['key']}"
        write_record(key, record, stream=target)


def run_a2_reducer(input_stream: TextIO, output_stream: TextIO | None = None) -> None:
    """Streaming reducer A2: giu mot record dau tien moi customerID."""

    target = output_stream or sys.stdout
    grouped: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for line in input_stream:
        if not line.strip():
            continue
        key, payload = decode_record(line)
        grouped[key].append(payload)
    for key in sorted(grouped):
        records = grouped[key]
        for index, record in enumerate(records):
            if index == 0:
                write_record(str(record["recordType"]), record, stream=target)
            else:
                write_record(
                    "DUPLICATE_COUNTER",
                    {"recordType": "DUPLICATE_COUNTER", "count": 1},
                    stream=target,
                )


def run_a3_mapper(input_stream: TextIO, output_stream: TextIO | None = None) -> None:
    """Streaming mapper A3: gan manifest A1/A2 vao cung key runId."""

    target = output_stream or sys.stdout
    for line in input_stream:
        if not line.strip():
            continue
        source, manifest = decode_record(line)
        run_id = str(manifest.get("runId", ""))
        if not run_id:
            raise ValueError("Manifest A3 thieu runId")
        write_record(
            run_id,
            {"source": source, "manifest": manifest},
            stream=target,
        )


def run_a3_reducer(input_stream: TextIO, output_stream: TextIO | None = None) -> None:
    """Streaming reducer A3: doi soat va tao quality report duy nhat."""

    target = output_stream or sys.stdout
    grouped: dict[str, dict[str, dict[str, Any]]] = defaultdict(dict)
    for line in input_stream:
        if not line.strip():
            continue
        run_id, payload = decode_record(line)
        source = str(payload["source"])
        grouped[run_id][source] = dict(payload["manifest"])
    for run_id in sorted(grouped):
        sources = grouped[run_id]
        if "A1" not in sources or "A2" not in sources:
            raise ValueError(f"A3 thieu manifest A1/A2 cho run {run_id}")
        report = build_quality_report(sources["A1"], sources["A2"])
        write_record("QUALITY", report, stream=target)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Hadoop Streaming adapters cho Module A")
    parser.add_argument(
        "stage",
        choices=(
            "a1-mapper",
            "a1-combiner",
            "a1-reducer",
            "a2-mapper",
            "a2-reducer",
            "a3-mapper",
            "a3-reducer",
        ),
    )
    parser.add_argument("--test-percentage", type=int, default=20)
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    if args.stage == "a1-mapper":
        run_a1_mapper(sys.stdin)
    elif args.stage == "a1-combiner":
        run_a1_combiner(sys.stdin)
    elif args.stage == "a1-reducer":
        run_a1_reducer(sys.stdin)
    elif args.stage == "a2-mapper":
        run_a2_mapper(sys.stdin, test_percentage=args.test_percentage)
    elif args.stage == "a2-reducer":
        run_a2_reducer(sys.stdin)
    elif args.stage == "a3-mapper":
        run_a3_mapper(sys.stdin)
    elif args.stage == "a3-reducer":
        run_a3_reducer(sys.stdin)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
