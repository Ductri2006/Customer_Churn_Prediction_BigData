from __future__ import annotations

from collections import defaultdict
from collections.abc import Iterable, Mapping
from typing import Any

from src.module_d.jobs.jt_d2_service_statistics.mapper import SERVICE_DIMENSIONS


def build_service_statistics(
    records: Iterable[Mapping[str, Any]],
    *,
    run_id: str,
    model_version: str,
) -> dict[str, Any]:
    """Tao bang total/churn/churnRate va sap xep category on dinh."""

    aggregates: dict[tuple[str, str], dict[str, int]] = defaultdict(
        lambda: {"total": 0, "churn": 0}
    )
    for record in records:
        key = (str(record["dimension"]), str(record["category"]))
        aggregates[key]["total"] += int(record["total"])
        aggregates[key]["churn"] += int(record["churn"])

    statistics: dict[str, list[dict[str, Any]]] = {}
    for dimension in SERVICE_DIMENSIONS:
        rows: list[dict[str, Any]] = []
        for (record_dimension, category), values in sorted(aggregates.items()):
            if record_dimension != dimension:
                continue
            total = values["total"]
            rows.append(
                {
                    "category": category,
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
        "dimensions": list(SERVICE_DIMENSIONS),
        "statistics": statistics,
    }
