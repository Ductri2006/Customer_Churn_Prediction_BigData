from __future__ import annotations

from src.common.constants import RISK_HIGH_THRESHOLD, RISK_MEDIUM_THRESHOLD


def classify_probability(probability: float, threshold: float) -> str:
    return "CHURN" if probability >= threshold else "STAY"


def risk_level(probability: float) -> str:
    if probability >= RISK_HIGH_THRESHOLD:
        return "HIGH"
    if probability >= RISK_MEDIUM_THRESHOLD:
        return "MEDIUM"
    return "LOW"
