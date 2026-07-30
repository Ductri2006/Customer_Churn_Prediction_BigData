from __future__ import annotations

from collections import defaultdict
from collections.abc import Iterable, Mapping
from typing import Any


def combine_segment_records(
    records: Iterable[Mapping[str, Any]],
) -> list[dict[str, Any]]:
    """Cong don record cung dimension/segment truoc khi shuffle."""

    totals: dict[tuple[str, str], dict[str, int]] = defaultdict(
        lambda: {"total": 0, "churn": 0}
    )
    for record in records:
        key = (str(record["dimension"]), str(record["segment"]))
        totals[key]["total"] += int(record["total"])
        totals[key]["churn"] += int(record["churn"])
    return [
        {"dimension": dimension, "segment": segment, **values}
        for (dimension, segment), values in sorted(totals.items())
    ]
