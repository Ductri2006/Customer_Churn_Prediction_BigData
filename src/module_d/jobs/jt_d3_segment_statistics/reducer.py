from __future__ import annotations

from collections import defaultdict
from collections.abc import Iterable, Mapping
from typing import Any


_TENURE_ORDER = {"0-12": 0, "13-24": 1, "25-48": 2, "49+": 3}


def tenure_bucket(tenure: int) -> str:
    """Ham tien ich de test ranh gioi tenure va dung chung voi mapper."""

    value = int(tenure)
    if value < 0:
        raise ValueError("tenure khong duoc am")
    if value <= 12:
        return "0-12"
    if value <= 24:
        return "13-24"
    if value <= 48:
        return "25-48"
    return "49+"


def build_segment_statistics(
    records: Iterable[Mapping[str, Any]],
    *,
    run_id: str,
    model_version: str,
) -> dict[str, Any]:
    """Tao bang total/churn/churnRate cho tenure va riskLevel."""

    aggregates: dict[tuple[str, str], dict[str, int]] = defaultdict(
        lambda: {"total": 0, "churn": 0}
    )
    for record in records:
        key = (str(record["dimension"]), str(record["segment"]))
        aggregates[key]["total"] += int(record["total"])
        aggregates[key]["churn"] += int(record["churn"])

    statistics: dict[str, list[dict[str, Any]]] = {}
    for dimension in ("tenure", "riskLevel"):
        matching = [
            (segment, values)
            for (record_dimension, segment), values in aggregates.items()
            if record_dimension == dimension
        ]
        if dimension == "tenure":
            matching.sort(key=lambda item: (_TENURE_ORDER.get(item[0], 99), item[0]))
        else:
            matching.sort(key=lambda item: item[0])
        rows: list[dict[str, Any]] = []
        for segment, values in matching:
            total = values["total"]
            rows.append(
                {
                    "segment": segment,
                    "total": total,
                    "churn": values["churn"],
                    "churnRate": round(values["churn"] / total, 6) if total else 0.0,
                }
            )
        statistics[dimension] = rows
    return {
        "status": "SUCCESS",
        "runId": run_id,
        "modelVersion": model_version,
        "dimensions": ["tenure", "riskLevel"],
        "statistics": statistics,
    }
