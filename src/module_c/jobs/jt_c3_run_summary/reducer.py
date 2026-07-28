from __future__ import annotations

from collections.abc import Iterable
from typing import Any

from src.common.exceptions import ReconciliationError


def reduce_run(
    records: Iterable[tuple[str, str, Any]],
    *,
    model_version: str,
    threshold: float,
    processed_at: str,
    outputs: dict[str, str],
) -> dict[str, Any]:
    values: dict[str, Any] = {}
    run_ids: set[str] = set()
    for run_id, name, value in records:
        run_ids.add(run_id)
        if name in values:
            raise ReconciliationError(f"Duplicate JT-C3 metric: {name}")
        values[name] = value
    if len(run_ids) != 1:
        raise ReconciliationError(f"JT-C3 expected one runId, got {run_ids}")
    run_id = next(iter(run_ids))

    input_rows = int(values["inputRows"])
    scored_rows = int(values["scoredRows"])
    rejected_rows = int(values["rejectedRows"])
    classification_counts = dict(values["classificationCounts"])
    risk_counts = dict(values["riskCounts"])

    if input_rows != scored_rows + rejected_rows:
        raise ReconciliationError(
            "inputRows must equal scoredRows + rejectedRows"
        )
    if scored_rows != sum(int(value) for value in classification_counts.values()):
        raise ReconciliationError(
            "scoredRows must equal CHURN + STAY"
        )
    if scored_rows != sum(int(value) for value in risk_counts.values()):
        raise ReconciliationError(
            "scoredRows must equal HIGH + MEDIUM + LOW"
        )

    return {
        "runId": run_id,
        "modelVersion": model_version,
        "status": "SUCCESS",
        "processedAt": processed_at,
        "threshold": threshold,
        "totals": {
            "inputRows": input_rows,
            "scoredRows": scored_rows,
            "rejectedRows": rejected_rows,
        },
        "classificationCounts": classification_counts,
        "riskCounts": risk_counts,
        "outputs": outputs,
        "reconciliation": {
            "inputEqualsScoredPlusRejected": True,
            "scoredEqualsClassificationTotal": True,
            "scoredEqualsRiskTotal": True,
        },
    }
