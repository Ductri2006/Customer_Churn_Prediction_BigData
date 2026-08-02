from __future__ import annotations

from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class QualityGateConfig:
    minimum_rows: int = 50
    minimum_rows_per_class: int = 10
    minimum_f1: float = 0.45
    minimum_recall: float = 0.45
    maximum_f1_regression: float = 0.05
    maximum_recall_regression: float = 0.05


def evaluate_quality_gate(
    metrics: dict[str, Any],
    *,
    class_counts: dict[str, int],
    active_metrics: dict[str, Any] | None,
    config: QualityGateConfig,
    artifact_format_version: int,
) -> dict[str, Any]:
    checks = {
        "minimumRows": int(metrics["evaluatedRows"]) >= config.minimum_rows,
        "twoClasses": len([value for value in class_counts.values() if value > 0]) == 2,
        "minimumRowsPerClass": min(class_counts.values(), default=0) >= config.minimum_rows_per_class,
        "minimumF1": float(metrics["f1"]) >= config.minimum_f1,
        "minimumRecall": float(metrics["recall"]) >= config.minimum_recall,
        "artifactFormatVersion": artifact_format_version == 1,
    }
    if active_metrics is not None:
        checks["maximumF1Regression"] = float(metrics["f1"]) >= float(active_metrics["f1"]) - config.maximum_f1_regression
        checks["maximumRecallRegression"] = float(metrics["recall"]) >= float(active_metrics["recall"]) - config.maximum_recall_regression
    return {
        "passed": all(checks.values()),
        "checks": checks,
        "config": config.__dict__,
    }
