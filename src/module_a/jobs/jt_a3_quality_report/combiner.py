from __future__ import annotations

from collections import defaultdict
from collections.abc import Iterable
from typing import Any


def combine_metrics(
    records: Iterable[tuple[str, str, Any]],
) -> list[tuple[str, str, Any]]:
    """Cộng metric số cùng tên; dictionary errorCounts được cộng theo reason."""

    numeric: dict[tuple[str, str], int] = defaultdict(int)
    errors: dict[tuple[str, str], dict[str, int]] = defaultdict(
        lambda: defaultdict(int)
    )
    for run_id, metric_name, value in records:
        key = (run_id, metric_name)
        if isinstance(value, dict):
            for reason, count in value.items():
                errors[key][str(reason)] += int(count)
        else:
            numeric[key] += int(value)
    combined: list[tuple[str, str, Any]] = [
        (run_id, metric, value)
        for (run_id, metric), value in sorted(numeric.items())
    ]
    combined.extend(
        (run_id, metric, dict(sorted(values.items())))
        for (run_id, metric), values in sorted(errors.items())
    )
    return combined
