from __future__ import annotations

from typing import Any


def _is_churn(value: Any) -> bool:
    return str(value or "").strip().upper() in {"CHURN", "YES", "1", "TRUE"}


def evaluate_prediction(row: dict[str, Any]) -> dict[str, Any]:
    """So sanh prediction voi actual va tra ve mot ket qua TP/FP/TN/FN."""

    actual_value = str(row.get("actual") or "").strip()
    if not actual_value:
        return {
            "runId": str(row.get("runId", "")),
            "modelVersion": str(row.get("modelVersion", "")),
            "outcome": "UNLABELED",
        }

    predicted_churn = _is_churn(row.get("prediction"))
    actual_churn = _is_churn(actual_value)
    if predicted_churn and actual_churn:
        outcome = "TP"
    elif predicted_churn and not actual_churn:
        outcome = "FP"
    elif not predicted_churn and actual_churn:
        outcome = "FN"
    else:
        outcome = "TN"
    return {
        "runId": str(row.get("runId", "")),
        "modelVersion": str(row.get("modelVersion", "")),
        "outcome": outcome,
    }
