from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from src.module_c.risk import classify_probability, risk_level


def classify_row(
    row: Mapping[str, Any],
    *,
    threshold: float,
    run_id: str,
    model_version: str,
) -> dict[str, Any]:
    if row.get("runId") != run_id:
        raise ValueError(f"Unexpected runId in scored row: {row.get('runId')!r}")
    if row.get("modelVersion") != model_version:
        raise ValueError(
            f"Unexpected modelVersion in scored row: {row.get('modelVersion')!r}"
        )
    probability = float(row["probability"])
    result = dict(row)
    result["prediction"] = classify_probability(probability, threshold)
    result["riskLevel"] = risk_level(probability)
    result["jobId"] = f"JT-C2-{run_id}"
    return result


def emit_counter_records(row: Mapping[str, Any]) -> list[tuple[str, str, int]]:
    return [
        ("RESULT", str(row["prediction"]), 1),
        ("RISK", str(row["riskLevel"]), 1),
    ]
