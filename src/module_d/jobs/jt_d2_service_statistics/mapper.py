from __future__ import annotations

from typing import Any


SERVICE_DIMENSIONS = ("Contract", "InternetService", "PaymentMethod")


def service_records(row: dict[str, Any]) -> list[dict[str, Any]]:
    """Phat mot TOTAL va mot CHURN cho moi chieu dich vu."""

    churn = str(row.get("prediction", "")).strip().upper() == "CHURN"
    result: list[dict[str, Any]] = []
    for dimension in SERVICE_DIMENSIONS:
        category = str(row.get(dimension) or "N/A").strip() or "N/A"
        result.append(
            {
                "dimension": dimension,
                "category": category,
                "total": 1,
                "churn": int(churn),
            }
        )
    return result
