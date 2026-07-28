from __future__ import annotations

from collections import defaultdict
from collections.abc import Iterable
from typing import Any


def combine_records(records: Iterable[dict[str, Any]]) -> list[dict[str, Any]]:
    """Cộng counter cục bộ; tuyệt đối không gộp hoặc làm mất customer row."""

    passthrough: list[dict[str, Any]] = []
    counters: dict[str, int] = defaultdict(int)
    for record in records:
        if record["recordType"] == "ERROR_COUNTER":
            counters[str(record["key"])] += int(record["count"])
        else:
            passthrough.append(record)
    passthrough.extend(
        {
            "recordType": "ERROR_COUNTER",
            "key": reason,
            "count": count,
        }
        for reason, count in sorted(counters.items())
    )
    return passthrough
