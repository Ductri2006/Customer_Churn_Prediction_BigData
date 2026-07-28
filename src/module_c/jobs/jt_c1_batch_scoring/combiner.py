from __future__ import annotations

from collections import Counter
from collections.abc import Iterable, Mapping
from typing import Any


def combine_reject_reasons(
    rejected_rows: Iterable[Mapping[str, Any]],
) -> dict[str, int]:
    """Optional local aggregation; prediction details are never combined."""
    return dict(Counter(str(row["errorReason"]) for row in rejected_rows))
