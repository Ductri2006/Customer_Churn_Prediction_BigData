from __future__ import annotations

from typing import Any


def tenure_bucket(tenure: int) -> str:
    """Chia so thang su dung theo cac bien canh nghiep vu cua Concept 1."""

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


def segment_records(row: dict[str, Any]) -> list[dict[str, Any]]:
    """Phat TOTAL/CHURN cho segment tenure va riskLevel."""

    churn = str(row.get("prediction", "")).strip().upper() == "CHURN"
    tenure = tenure_bucket(int(float(str(row.get("tenure", "0") or "0"))))
    risk = str(row.get("riskLevel") or "N/A").strip() or "N/A"
    return [
        {
            "dimension": "tenure",
            "segment": tenure,
            "total": 1,
            "churn": int(churn),
        },
        {
            "dimension": "riskLevel",
            "segment": risk,
            "total": 1,
            "churn": int(churn),
        },
    ]
