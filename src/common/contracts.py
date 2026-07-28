from __future__ import annotations

from collections.abc import Iterable, Mapping, Sequence
from typing import Any

from src.common.constants import (
    ARTIFACT_FORMAT_VERSION,
    ARTIFACT_TYPE,
    FEATURE_COLUMNS,
)
from src.common.exceptions import ContractError


def require_columns(actual: Iterable[str], required: Sequence[str], context: str) -> None:
    actual_set = set(actual)
    missing = [column for column in required if column not in actual_set]
    if missing:
        raise ContractError(f"{context} is missing required columns: {missing}")


def validate_model_metadata(
    metadata: Mapping[str, Any],
    expected_model_version: str | None = None,
) -> None:
    required = {
        "artifactType",
        "artifactFormatVersion",
        "modelVersion",
        "threshold",
        "featureColumns",
        "numericColumns",
        "categoricalColumns",
        "trainedAt",
        "trainingRunId",
        "metrics",
        "codeVersion",
        "libraryVersions",
    }
    missing = sorted(required - metadata.keys())
    if missing:
        raise ContractError(f"Model metadata is missing keys: {missing}")

    if metadata["artifactType"] != ARTIFACT_TYPE:
        raise ContractError(f"Unsupported artifactType: {metadata['artifactType']!r}")
    if metadata["artifactFormatVersion"] != ARTIFACT_FORMAT_VERSION:
        raise ContractError(
            "Unsupported artifactFormatVersion: "
            f"{metadata['artifactFormatVersion']!r}"
        )
    if list(metadata["featureColumns"]) != FEATURE_COLUMNS:
        raise ContractError("Model featureColumns do not match the inference contract")

    threshold = metadata["threshold"]
    if not isinstance(threshold, (int, float)) or not 0.0 <= float(threshold) <= 1.0:
        raise ContractError(f"Invalid model threshold: {threshold!r}")

    if expected_model_version and metadata["modelVersion"] != expected_model_version:
        raise ContractError(
            "Model version mismatch: "
            f"expected {expected_model_version!r}, "
            f"got {metadata['modelVersion']!r}"
        )
