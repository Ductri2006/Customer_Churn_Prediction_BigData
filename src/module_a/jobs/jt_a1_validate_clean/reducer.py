from __future__ import annotations

from collections import defaultdict
from collections.abc import Iterable
from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class A1ReduceResult:
    valid_rows: list[dict[str, Any]]
    rejected_rows: list[dict[str, Any]]
    error_counts: dict[str, int]


def reduce_records(records: Iterable[dict[str, Any]]) -> A1ReduceResult:
    """Tổng hợp A1 và phát hiện customerID bị lặp sau bước shuffle."""

    valid_rows: list[dict[str, Any]] = []
    rejected_rows: list[dict[str, Any]] = []
    error_counts: dict[str, int] = defaultdict(int)
    seen_ids: set[str] = set()

    # Sort theo rowNumber giúp local runner cho kết quả ổn định như thứ tự file.
    ordered = sorted(records, key=lambda item: int(item.get("rowNumber", 0)))
    for record in ordered:
        record_type = record["recordType"]
        if record_type == "ERROR_COUNTER":
            error_counts[str(record["key"])] += int(record["count"])
            continue
        if record_type == "REJECTED":
            rejected_rows.append(record)
            continue
        if record_type != "VALID":
            raise ValueError(f"Record type không hỗ trợ: {record_type!r}")

        customer_id = str(record["key"])
        if customer_id in seen_ids:
            reason = "duplicate customerID"
            rejected_rows.append(
                {
                    "recordType": "REJECTED",
                    "key": reason,
                    "rowNumber": int(record["rowNumber"]),
                    "customerID": customer_id,
                    "errorReason": reason,
                    "rawRecord": dict(record.get("rawRecord") or record["row"]),
                }
            )
            error_counts[reason] += 1
            continue
        seen_ids.add(customer_id)
        valid_rows.append(dict(record["row"]))

    return A1ReduceResult(
        valid_rows=valid_rows,
        rejected_rows=rejected_rows,
        error_counts=dict(sorted(error_counts.items())),
    )
