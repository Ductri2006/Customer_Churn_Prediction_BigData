from __future__ import annotations

from collections import Counter
from collections.abc import Iterable


def combine_counts(
    records: Iterable[tuple[str, str, int]],
) -> dict[tuple[str, str], int]:
    totals: Counter[tuple[str, str]] = Counter()
    for group, key, value in records:
        totals[(group, key)] += value
    return dict(totals)
