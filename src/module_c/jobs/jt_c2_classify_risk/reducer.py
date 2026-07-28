from __future__ import annotations

from collections.abc import Mapping


def reduce_classification_counts(
    combined: Mapping[tuple[str, str], int],
) -> dict[str, int]:
    return {
        "CHURN": int(combined.get(("RESULT", "CHURN"), 0)),
        "STAY": int(combined.get(("RESULT", "STAY"), 0)),
    }


def reduce_risk_counts(
    combined: Mapping[tuple[str, str], int],
) -> dict[str, int]:
    return {
        "HIGH": int(combined.get(("RISK", "HIGH"), 0)),
        "MEDIUM": int(combined.get(("RISK", "MEDIUM"), 0)),
        "LOW": int(combined.get(("RISK", "LOW"), 0)),
    }
