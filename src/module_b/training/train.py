from __future__ import annotations

import argparse
import hashlib
import json
import os
import platform
import sys
from pathlib import Path
from typing import Any

import joblib
import numpy as np
import pandas as pd
import sklearn
from sklearn.model_selection import train_test_split

from src.common.constants import (
    ARTIFACT_FORMAT_VERSION,
    ARTIFACT_TYPE,
    CATEGORICAL_COLUMNS,
    FEATURE_COLUMNS,
    ID_COLUMN,
    NUMERIC_COLUMNS,
    TARGET_COLUMN,
    TRAINING_COLUMNS,
)
from src.common.contracts import require_columns
from src.common.io_utils import (
    read_json,
    storage_backend_for_root,
    validate_identifier,
    write_json_atomic,
)
from src.common.model_artifact import save_model_artifact
from src.common.time_utils import compact_utc_timestamp, utc_now_iso
from src.module_b.training.pipeline import (
    build_training_pipeline,
    calculate_metrics,
    choose_threshold,
    normalize_target,
)
from src.storage.base import PublishPolicy, StorageBackend


DEFAULT_CONFIG: dict[str, Any] = {
    "validation_size": 0.2,
    "random_state": 42,
    "max_iter": 1000,
    "class_weight": None,
    "threshold_strategy": "maximize_f1",
    "fixed_threshold": 0.5,
    "code_version": "concept1-rebuild-1.0.0",
}


def _load_config(path: Path | None) -> dict[str, Any]:
    config = DEFAULT_CONFIG.copy()
    if path is not None:
        config.update(read_json(path))
    validation_size = float(config["validation_size"])
    if not 0.0 < validation_size < 0.5:
        raise ValueError("validation_size must be greater than 0 and less than 0.5")
    config["validation_size"] = validation_size
    config["random_state"] = int(config["random_state"])
    config["max_iter"] = int(config["max_iter"])
    return config


def _model_version(
    training_run_id: str,
    code_version: str,
    trained_at: str,
) -> str:
    digest = hashlib.sha256(
        f"{training_run_id}|{code_version}|{trained_at}".encode("utf-8")
    ).hexdigest()[:10]
    return f"model-{compact_utc_timestamp()}-{digest}"


def train_model(
    input_csv: Path,
    output_dir: Path,
    *,
    training_run_id: str,
    config_path: Path | None = None,
    model_version: str | None = None,
    storage: StorageBackend | None = None,
) -> dict[str, Any]:
    """Execute B1-B4 and return the published model manifest."""
    validate_identifier(training_run_id, "training_run_id")
    if model_version is not None:
        validate_identifier(model_version, "model_version")
    config = _load_config(config_path)

    frame = pd.read_csv(input_csv, dtype=str, keep_default_na=False)
    require_columns(frame.columns, TRAINING_COLUMNS, "Training CSV")
    if frame.empty:
        raise ValueError("Training CSV contains no data rows")
    if frame[ID_COLUMN].astype("string").str.strip().eq("").any():
        raise ValueError("Training CSV contains an empty customerID")
    if frame[ID_COLUMN].duplicated().any():
        raise ValueError("Training CSV contains duplicate customerID values")

    y = normalize_target(frame[TARGET_COLUMN])
    if len(np.unique(y)) < 2:
        raise ValueError("Training requires both Churn classes")
    class_counts = np.bincount(y, minlength=2)
    if class_counts.min() < 2:
        raise ValueError("Training requires at least two rows in each Churn class")

    features = frame[FEATURE_COLUMNS].copy()
    for column in NUMERIC_COLUMNS:
        features[column] = pd.to_numeric(
            features[column].replace("", np.nan), errors="coerce"
        )
        invalid_mask = (
            frame[column].astype("string").str.strip().ne("")
            & features[column].isna()
        )
        if invalid_mask.any():
            row_numbers = (invalid_mask[invalid_mask].index + 2).tolist()
            raise ValueError(
                f"Training column {column} has invalid numeric values "
                f"at CSV rows {row_numbers[:10]}"
            )
    for column in CATEGORICAL_COLUMNS:
        features[column] = features[column].replace("", np.nan)

    train_x, validation_x, train_y, validation_y = train_test_split(
        features,
        y,
        test_size=config["validation_size"],
        random_state=config["random_state"],
        stratify=y,
    )

    pipeline = build_training_pipeline(
        random_state=config["random_state"],
        max_iter=config["max_iter"],
        class_weight=config["class_weight"],
    )
    pipeline.fit(train_x, train_y)
    validation_probabilities = pipeline.predict_proba(validation_x)[:, 1]
    threshold, threshold_reason = choose_threshold(
        validation_y,
        validation_probabilities,
        str(config["threshold_strategy"]),
        float(config["fixed_threshold"]),
    )
    metrics = calculate_metrics(validation_y, validation_probabilities, threshold)
    metrics["thresholdReason"] = threshold_reason

    trained_at = utc_now_iso()
    resolved_model_version = model_version or _model_version(
        training_run_id,
        str(config["code_version"]),
        trained_at,
    )
    metadata: dict[str, Any] = {
        "artifactType": ARTIFACT_TYPE,
        "artifactFormatVersion": ARTIFACT_FORMAT_VERSION,
        "executionMode": os.environ.get("EXECUTION_MODE", "LOCAL"),
        "modelVersion": resolved_model_version,
        "threshold": threshold,
        "thresholdReason": threshold_reason,
        "featureColumns": FEATURE_COLUMNS,
        "numericColumns": NUMERIC_COLUMNS,
        "categoricalColumns": CATEGORICAL_COLUMNS,
        "trainedAt": trained_at,
        "trainingRunId": training_run_id,
        "trainingInput": str(input_csv.resolve()),
        "trainingRows": int(len(train_x)),
        "validationRows": int(len(validation_x)),
        "metrics": metrics,
        "codeVersion": str(config["code_version"]),
        "config": config,
        "libraryVersions": {
            "python": platform.python_version(),
            "pandas": pd.__version__,
            "numpy": np.__version__,
            "scikitLearn": sklearn.__version__,
            "joblib": joblib.__version__,
        },
    }

    backend, output_parent = storage_backend_for_root(output_dir.parent, storage)
    destination = backend.join(output_parent, output_dir.name)
    staging_area = backend.create_staging(
        output_parent,
        prefix=f".{output_dir.name}.",
        suffix=".staging",
    )
    staging = staging_area.local_path
    try:
        save_model_artifact(staging / "churn_pipeline.joblib", pipeline, metadata)
        write_json_atomic(staging / "model_manifest.json", metadata)
        write_json_atomic(staging / "metrics.json", metrics)
        backend.mark_success(staging_area)
        backend.publish(
            staging_area,
            destination,
            policy=PublishPolicy.LEGACY_REPLACE,
        )
    except BaseException:
        backend.cleanup(staging_area)
        raise
    return metadata


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Module B: train and package the customer churn model."
    )
    parser.add_argument("--input", required=True, type=Path, help="Clean train.csv")
    parser.add_argument("--output-dir", required=True, type=Path)
    parser.add_argument("--training-run-id", required=True)
    parser.add_argument("--config", type=Path)
    parser.add_argument("--model-version")
    return parser


def main(argv: list[str] | None = None) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    args = build_parser().parse_args(argv)
    manifest = train_model(
        args.input,
        args.output_dir,
        training_run_id=args.training_run_id,
        config_path=args.config,
        model_version=args.model_version,
    )
    json.dump(manifest, sys.stdout, ensure_ascii=False, indent=2)
    sys.stdout.write("\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
