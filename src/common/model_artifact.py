from __future__ import annotations

from pathlib import Path
from typing import Any

import joblib

from src.common.contracts import validate_model_metadata
from src.common.exceptions import ContractError


def save_model_artifact(path: Path, pipeline: Any, metadata: dict[str, Any]) -> None:
    validate_model_metadata(metadata)
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary_path = path.with_name(f".{path.name}.tmp")
    try:
        joblib.dump({"pipeline": pipeline, "metadata": metadata}, temporary_path)
        temporary_path.replace(path)
    finally:
        temporary_path.unlink(missing_ok=True)


def load_model_artifact(
    path: Path,
    expected_model_version: str | None = None,
) -> tuple[Any, dict[str, Any]]:
    if not path.is_file():
        raise ContractError(f"Model artifact does not exist: {path}")
    payload = joblib.load(path)
    if not isinstance(payload, dict) or set(payload) != {"pipeline", "metadata"}:
        raise ContractError("Invalid model artifact payload")
    pipeline = payload["pipeline"]
    metadata = payload["metadata"]
    if not hasattr(pipeline, "predict_proba"):
        raise ContractError("Artifact pipeline does not implement predict_proba")
    if not isinstance(metadata, dict):
        raise ContractError("Artifact metadata must be a dictionary")
    validate_model_metadata(metadata, expected_model_version)
    return pipeline, metadata
