from __future__ import annotations

from collections import Counter
from collections.abc import Iterable
from typing import Any


def combine_evaluation(records: Iterable[dict[str, Any]]) -> dict[str, int]:
    """Cong don confusion counters o phia Combiner de giam du lieu shuffle."""

    counts: Counter[str] = Counter()
    for record in records:
        counts[str(record["outcome"])] += 1
    return dict(sorted(counts.items()))
