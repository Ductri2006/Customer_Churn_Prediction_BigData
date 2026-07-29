from __future__ import annotations

from collections.abc import Mapping
from decimal import Decimal
from pathlib import Path
from typing import Any
from uuid import uuid4

import numpy as np
import pandas as pd

from src.common.constants import (
    CATEGORICAL_COLUMNS,
    FEATURE_COLUMNS,
    ID_COLUMN,
)
from src.common.data_contracts import CATEGORY_VALUES
from src.common.model_artifact import load_model_artifact
from src.common.time_utils import utc_now_iso
from src.module_c.risk import classify_probability, risk_level


class PredictionValidationError(ValueError):
    def __init__(self, fields: dict[str, str]) -> None:
        self.fields = fields
        super().__init__("Dữ liệu khách hàng chưa hợp lệ")


def _is_missing_or_non_finite_scalar(value: Any) -> bool:
    if isinstance(value, Decimal):
        return not value.is_finite()
    if isinstance(value, (float, np.floating)):
        return not bool(np.isfinite(value))
    if not pd.api.types.is_scalar(value):
        return False
    missing = pd.isna(value)
    return isinstance(missing, (bool, np.bool_)) and bool(missing)


def _required_text(
    payload: Mapping[str, Any],
    column: str,
    errors: dict[str, str],
) -> str | None:
    value = payload.get(column)
    if value is None:
        errors[column] = "Trường này là bắt buộc"
        return None
    if _is_missing_or_non_finite_scalar(value):
        errors[column] = "Không được là NaN hoặc vô cực"
        return None
    text = str(value).strip()
    if not text:
        errors[column] = "Trường này là bắt buộc"
        return None
    return text


def _non_negative_integer(
    payload: Mapping[str, Any],
    column: str,
    errors: dict[str, str],
) -> int | None:
    raw = _required_text(payload, column, errors)
    if raw is None:
        return None
    try:
        value = int(raw)
    except ValueError:
        errors[column] = "Phải là số nguyên không âm"
        return None
    if value < 0:
        errors[column] = "Không được âm"
        return None
    return value


def _non_negative_decimal(
    payload: Mapping[str, Any],
    column: str,
    errors: dict[str, str],
    *,
    allow_blank: bool = False,
) -> float | None:
    value = payload.get(column)
    if value is None:
        errors[column] = "Trường này là bắt buộc"
        return None
    raw = str(value).strip()
    if allow_blank and not raw:
        return float(np.nan)
    if not raw:
        errors[column] = "Trường này là bắt buộc"
        return None
    try:
        parsed = float(raw)
    except ValueError:
        errors[column] = "Phải là số không âm"
        return None
    if not np.isfinite(parsed) or parsed < 0:
        errors[column] = "Phải là số không âm"
        return None
    return parsed


def _category(
    payload: Mapping[str, Any],
    column: str,
    errors: dict[str, str],
) -> str | None:
    raw = _required_text(payload, column, errors)
    if raw is None:
        return None
    canonical_by_case = {
        value.casefold(): value for value in CATEGORY_VALUES[column]
    }
    canonical = canonical_by_case.get(raw.casefold())
    if canonical is None:
        errors[column] = f"Chỉ nhận một trong {list(CATEGORY_VALUES[column])}"
    return canonical


def validate_prediction_payload(
    payload: Mapping[str, Any],
    *,
    require_customer_id: bool = True,
) -> dict[str, Any]:
    errors: dict[str, str] = {}
    normalized: dict[str, Any] = {}

    if require_customer_id:
        normalized[ID_COLUMN] = _required_text(payload, ID_COLUMN, errors)
    else:
        supplied_id = str(payload.get(ID_COLUMN) or "").strip()
        normalized[ID_COLUMN] = supplied_id or f"anonymous-{uuid4()}"

    senior_citizen = _non_negative_integer(payload, "SeniorCitizen", errors)
    if senior_citizen is not None and senior_citizen not in {0, 1}:
        errors["SeniorCitizen"] = "Chỉ nhận 0 hoặc 1"
    normalized["SeniorCitizen"] = senior_citizen
    normalized["tenure"] = _non_negative_integer(payload, "tenure", errors)
    normalized["MonthlyCharges"] = _non_negative_decimal(
        payload, "MonthlyCharges", errors
    )
    normalized["TotalCharges"] = _non_negative_decimal(
        payload, "TotalCharges", errors, allow_blank=True
    )

    for column in CATEGORICAL_COLUMNS:
        normalized[column] = _category(payload, column, errors)

    if errors:
        raise PredictionValidationError(errors)

    return {
        ID_COLUMN: normalized[ID_COLUMN],
        **{column: normalized[column] for column in FEATURE_COLUMNS},
    }


class PredictionService:
    def __init__(self, pipeline: Any, metadata: dict[str, Any]) -> None:
        self._pipeline = pipeline
        self.metadata = metadata

    @classmethod
    def from_artifact(cls, model_path: Path) -> "PredictionService":
        pipeline, metadata = load_model_artifact(model_path)
        return cls.from_components(pipeline, metadata)

    @classmethod
    def from_components(
        cls,
        pipeline: Any,
        metadata: Mapping[str, Any],
    ) -> "PredictionService":
        return cls(pipeline, dict(metadata))

    def predict(self, payload: Mapping[str, Any], *, source: str) -> dict[str, Any]:
        normalized = validate_prediction_payload(
            payload,
            require_customer_id=source != "FORM",
        )
        return self._predict_normalized([normalized], source=source)[0]

    def predict_batch(
        self,
        payloads: list[Mapping[str, Any]],
        *,
        source: str,
    ) -> list[dict[str, Any] | PredictionValidationError]:
        """Predict many rows with one sklearn pipeline call.

        Results stay aligned with ``payloads``; invalid rows return their
        validation error so upload processing can preserve row-level rejects.
        """

        normalized: list[dict[str, Any] | None] = []
        results: list[dict[str, Any] | PredictionValidationError | None] = []
        valid_positions: list[int] = []
        for position, payload in enumerate(payloads):
            try:
                value = validate_prediction_payload(payload)
            except PredictionValidationError as error:
                normalized.append(None)
                results.append(error)
                continue
            normalized.append(value)
            results.append(None)
            valid_positions.append(position)

        if valid_positions:
            predictions = self._predict_normalized(
                [normalized[position] for position in valid_positions if normalized[position] is not None],
                source=source,
            )
            for position, prediction in zip(valid_positions, predictions):
                results[position] = prediction
        return [result for result in results if result is not None]

    def _predict_normalized(
        self,
        normalized_rows: list[dict[str, Any]],
        *,
        source: str,
    ) -> list[dict[str, Any]]:
        if not normalized_rows:
            return []
        frame = pd.DataFrame(
            [[normalized[column] for column in FEATURE_COLUMNS] for normalized in normalized_rows],
            columns=FEATURE_COLUMNS,
        )
        probabilities = self._pipeline.predict_proba(frame)
        probability_values = np.asarray(probabilities)[:, 1]
        threshold = float(self.metadata["threshold"])
        return [
            {
                "requestId": str(uuid4()),
                "customerID": normalized[ID_COLUMN],
                "source": source,
                "modelVersion": str(self.metadata["modelVersion"]),
                "probability": float(probability),
                "prediction": classify_probability(float(probability), threshold),
                "riskLevel": risk_level(float(probability)),
                "featureSnapshot": {
                    column: normalized[column] for column in FEATURE_COLUMNS
                },
                "createdAt": utc_now_iso(),
            }
            for normalized, probability in zip(normalized_rows, probability_values)
        ]
