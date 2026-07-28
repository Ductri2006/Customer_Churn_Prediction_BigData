from __future__ import annotations

import json
import math
from collections.abc import Mapping
from typing import Any

import numpy as np
import pandas as pd

from src.common.constants import (
    CATEGORICAL_COLUMNS,
    FEATURE_COLUMNS,
    ID_COLUMN,
    NUMERIC_COLUMNS,
    TARGET_COLUMN,
)
from src.module_b.training.pipeline import normalize_target


def _clean_feature_record(row: Mapping[str, Any]) -> dict[str, Any]:
    cleaned: dict[str, Any] = {}
    for column in NUMERIC_COLUMNS:
        raw_value = row.get(column, "")
        text = "" if raw_value is None else str(raw_value).strip()
        if text == "":
            cleaned[column] = np.nan
            continue
        try:
            numeric = float(text)
        except ValueError as exc:
            raise ValueError(f"{column} is not numeric: {raw_value!r}") from exc
        if not math.isfinite(numeric):
            raise ValueError(f"{column} must be finite")
        cleaned[column] = numeric

    for column in CATEGORICAL_COLUMNS:
        raw_value = row.get(column, "")
        text = "" if raw_value is None else str(raw_value).strip()
        cleaned[column] = text if text else np.nan
    return cleaned


def _actual_label(row: Mapping[str, Any]) -> str:
    if TARGET_COLUMN not in row:
        return ""
    value = row.get(TARGET_COLUMN)
    if value is None or str(value).strip() == "":
        return ""
    normalized = normalize_target(pd.Series([value]))[0]
    return "Yes" if int(normalized) == 1 else "No"


def prepare_row(
    row: Mapping[str, Any],
    *,
    metadata: Mapping[str, Any],
    run_id: str,
    processed_at: str,
    source_file: str,
    input_path: str,
    row_number: int,
) -> tuple[dict[str, Any], dict[str, Any]]:
    """Validate one input record and prepare it for chunked model inference."""
    customer_id = str(row.get(ID_COLUMN, "") or "").strip()
    if not customer_id:
        raise ValueError("customerID is empty")

    cleaned_features = _clean_feature_record(row)
    snapshot = {
        column: (
            None
            if pd.isna(cleaned_features[column])
            else cleaned_features[column]
        )
        for column in FEATURE_COLUMNS
    }
    prepared = {
        "runId": run_id,
        "modelVersion": metadata["modelVersion"],
        "processedAt": processed_at,
        "sourceFile": source_file,
        "customerID": customer_id,
        "probability": "",
        "prediction": "",
        "riskLevel": "",
        "actual": _actual_label(row),
        "Contract": str(row.get("Contract", "") or "").strip(),
        "InternetService": str(row.get("InternetService", "") or "").strip(),
        "PaymentMethod": str(row.get("PaymentMethod", "") or "").strip(),
        "tenure": (
            ""
            if pd.isna(cleaned_features["tenure"])
            else f"{cleaned_features['tenure']:g}"
        ),
        "jobId": f"JT-C1-{run_id}",
        "inputPath": input_path,
        "featureSnapshot": json.dumps(
            snapshot,
            ensure_ascii=False,
            sort_keys=True,
            allow_nan=False,
            separators=(",", ":"),
        ),
        "_rowNumber": row_number,
    }
    return prepared, cleaned_features


def attach_probability(
    prepared: Mapping[str, Any],
    probability: float,
) -> dict[str, Any]:
    if not math.isfinite(probability) or not 0.0 <= probability <= 1.0:
        raise ValueError(f"predict_proba returned invalid probability {probability!r}")
    result = dict(prepared)
    result["probability"] = f"{probability:.12f}"
    return result


def score_row(
    row: Mapping[str, Any],
    *,
    pipeline: Any,
    metadata: Mapping[str, Any],
    run_id: str,
    processed_at: str,
    source_file: str,
    input_path: str,
    row_number: int,
) -> dict[str, Any]:
    """Score one record; retained for mapper-level tests and single-row inference."""
    prepared, cleaned_features = prepare_row(
        row,
        metadata=metadata,
        run_id=run_id,
        processed_at=processed_at,
        source_file=source_file,
        input_path=input_path,
        row_number=row_number,
    )
    feature_frame = pd.DataFrame(
        [[cleaned_features[column] for column in FEATURE_COLUMNS]],
        columns=FEATURE_COLUMNS,
    )
    probability = float(pipeline.predict_proba(feature_frame)[0, 1])
    return attach_probability(prepared, probability)


def rejected_record(
    row: Mapping[str, Any],
    *,
    reason: str,
    run_id: str,
    model_version: str,
    processed_at: str,
    source_file: str,
    row_number: int,
) -> dict[str, Any]:
    return {
        "runId": run_id,
        "modelVersion": model_version,
        "processedAt": processed_at,
        "sourceFile": source_file,
        "rowNumber": row_number,
        "customerID": str(row.get(ID_COLUMN, "") or "").strip(),
        "errorReason": reason,
        "rawRecord": json.dumps(
            dict(row),
            ensure_ascii=False,
            sort_keys=True,
            allow_nan=False,
            separators=(",", ":"),
        ),
    }
