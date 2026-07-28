from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class A2ReduceResult:
    train_rows: list[dict[str, Any]]
    test_rows: list[dict[str, Any]]
    duplicate_count: int


def reduce_split_records(records: Iterable[dict[str, Any]]) -> A2ReduceResult:
    """Loại ID lặp phòng thủ và bảo đảm một ID không nằm ở cả hai tập."""

    train_rows: list[dict[str, Any]] = []
    test_rows: list[dict[str, Any]] = []
    seen_ids: set[str] = set()
    duplicate_count = 0
    for record in sorted(records, key=lambda item: str(item["key"])):
        customer_id = str(record["key"])
        if customer_id in seen_ids:
            duplicate_count += 1
            continue
        seen_ids.add(customer_id)
        if record["recordType"] == "TRAIN":
            train_rows.append(dict(record["row"]))
        elif record["recordType"] == "TEST":
            test_rows.append(dict(record["row"]))
        else:
            raise ValueError(f"Record type không hỗ trợ: {record['recordType']!r}")
    return A2ReduceResult(train_rows, test_rows, duplicate_count)
