from __future__ import annotations

from collections import Counter
from collections.abc import Iterable, Mapping
from typing import Any


def _safe_ratio(numerator: int, denominator: int) -> float:
    return round(numerator / denominator, 6) if denominator else 0.0


def build_evaluation_report(
    records: Iterable[Mapping[str, Any]],
    *,
    run_id: str,
    model_version: str,
) -> dict[str, Any]:
    """Gom TP/FP/TN/FN va tinh metric voi phep chia an toan."""

    counts: Counter[str] = Counter()
    for record in records:
        counts[str(record["outcome"])] += int(record.get("count", 1))

    tp = counts["TP"]
    fp = counts["FP"]
    tn = counts["TN"]
    fn = counts["FN"]
    evaluated_rows = tp + fp + tn + fn
    if evaluated_rows:
        metrics: dict[str, Any] = {
            "accuracy": _safe_ratio(tp + tn, evaluated_rows),
            "precision": _safe_ratio(tp, tp + fp),
            "recall": _safe_ratio(tp, tp + fn),
            "f1": _safe_ratio(2 * tp, 2 * tp + fp + fn),
        }
        status = "SUCCESS"
    else:
        metrics = {
            "accuracy": None,
            "precision": None,
            "recall": None,
            "f1": None,
        }
        status = "N/A"
    return {
        "status": status,
        "runId": run_id,
        "modelVersion": model_version,
        "evaluatedRows": evaluated_rows,
        "unlabeledRows": counts["UNLABELED"],
        "confusionMatrix": {"TP": tp, "FP": fp, "TN": tn, "FN": fn},
        "metrics": metrics,
    }
