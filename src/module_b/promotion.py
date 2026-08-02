from __future__ import annotations

import hashlib
import json
import os
import platform
from pathlib import Path
from typing import Any

import joblib
import numpy as np
import pandas as pd
import sklearn

from src.common.constants import ARTIFACT_FORMAT_VERSION, ARTIFACT_TYPE, CATEGORICAL_COLUMNS, FEATURE_COLUMNS, NUMERIC_COLUMNS, TARGET_COLUMN, TRAINING_COLUMNS
from src.common.contracts import require_columns
from src.common.io_utils import read_json, write_json_atomic
from src.common.model_artifact import save_model_artifact
from src.common.time_utils import compact_utc_timestamp, utc_now_iso
from src.module_b.evaluation import (
    deterministic_stratified_split,
    prepare_features,
    split_module_a_training,
)
from src.module_b.model_registry import ModelRegistry
from src.module_b.quality_gates import QualityGateConfig, evaluate_quality_gate
from src.module_b.training.pipeline import build_training_pipeline, calculate_metrics, choose_threshold, normalize_target


def _model_version(dataset_version: str) -> str:
    timestamp = compact_utc_timestamp()
    digest = hashlib.sha256(f"{dataset_version}|{timestamp}".encode()).hexdigest()[:10]
    return f"model-{timestamp}-{digest}"


def train_candidate(
    input_csv: Path,
    models_root: Path,
    *,
    final_test_csv: Path | None = None,
    dataset_version: str,
    training_run_id: str,
    seed: str = "customer-churn-v1",
    model_version: str | None = None,
    gate_config: QualityGateConfig | None = None,
) -> dict[str, Any]:
    def read_canonical(path: Path, label: str) -> pd.DataFrame:
        source = pd.read_csv(path, dtype=str, keep_default_na=False)
        require_columns(source.columns, TRAINING_COLUMNS, label)
        if source.empty:
            raise ValueError(f"{label} contains no rows")
        normalized = normalize_target(source[TARGET_COLUMN])
        if len(np.unique(normalized)) != 2:
            raise ValueError(f"{label} requires both Churn classes")
        canonical_source = source.copy()
        canonical_source[TARGET_COLUMN] = np.where(normalized == 1, "Yes", "No")
        return canonical_source

    canonical = read_canonical(input_csv, "Labeled training dataset")
    if final_test_csv is None:
        splits, split_manifest = deterministic_stratified_split(
            canonical, seed=seed
        )
    else:
        canonical_final_test = read_canonical(
            final_test_csv, "Module A final test dataset"
        )
        splits, split_manifest = split_module_a_training(
            canonical,
            canonical_final_test,
            seed=seed,
        )
    for name, split in splits.items():
        if split.empty or len(set(split[TARGET_COLUMN])) != 2:
            raise ValueError(f"{name} split must contain both Churn classes")

    training_x = prepare_features(splits["training"], FEATURE_COLUMNS, NUMERIC_COLUMNS, CATEGORICAL_COLUMNS)
    validation_x = prepare_features(splits["validation"], FEATURE_COLUMNS, NUMERIC_COLUMNS, CATEGORICAL_COLUMNS)
    promotion_x = prepare_features(splits["promotionEvaluation"], FEATURE_COLUMNS, NUMERIC_COLUMNS, CATEGORICAL_COLUMNS)
    final_x = prepare_features(splits["finalTest"], FEATURE_COLUMNS, NUMERIC_COLUMNS, CATEGORICAL_COLUMNS)
    training_y = normalize_target(splits["training"][TARGET_COLUMN])
    validation_y = normalize_target(splits["validation"][TARGET_COLUMN])
    promotion_y = normalize_target(splits["promotionEvaluation"][TARGET_COLUMN])
    final_y = normalize_target(splits["finalTest"][TARGET_COLUMN])

    pipeline = build_training_pipeline(random_state=42, max_iter=1000, class_weight=None)
    pipeline.fit(training_x, training_y)
    validation_probabilities = pipeline.predict_proba(validation_x)[:, 1]
    threshold, threshold_reason = choose_threshold(validation_y, validation_probabilities, "maximize_f1", 0.5)
    validation_metrics = calculate_metrics(validation_y, validation_probabilities, threshold)
    promotion_metrics = calculate_metrics(promotion_y, pipeline.predict_proba(promotion_x)[:, 1], threshold)
    final_metrics = calculate_metrics(final_y, pipeline.predict_proba(final_x)[:, 1], threshold)

    registry = ModelRegistry(models_root)
    active = registry.resolve_active()
    active_metrics = None
    if active is not None:
        active_metrics = read_json(registry.model_directory(str(active["modelVersion"])) / "metrics.json").get("promotionEvaluation")
    class_counts = {
        "No": int((splits["promotionEvaluation"][TARGET_COLUMN] == "No").sum()),
        "Yes": int((splits["promotionEvaluation"][TARGET_COLUMN] == "Yes").sum()),
    }
    gate = evaluate_quality_gate(
        promotion_metrics,
        class_counts=class_counts,
        active_metrics=active_metrics,
        config=gate_config or QualityGateConfig(),
        artifact_format_version=ARTIFACT_FORMAT_VERSION,
    )
    resolved_version = model_version or _model_version(dataset_version)
    created_at = utc_now_iso()
    metadata = {
        "artifactType": ARTIFACT_TYPE,
        "artifactFormatVersion": ARTIFACT_FORMAT_VERSION,
        "executionMode": "LOCAL_BATCH_RETRAINING",
        "modelVersion": resolved_version,
        "threshold": threshold,
        "thresholdReason": threshold_reason,
        "featureColumns": FEATURE_COLUMNS,
        "numericColumns": NUMERIC_COLUMNS,
        "categoricalColumns": CATEGORICAL_COLUMNS,
        "trainedAt": created_at,
        "trainingRunId": training_run_id,
        "trainingInput": str(input_csv.resolve()),
        "finalTestInput": (
            str(final_test_csv.resolve()) if final_test_csv is not None else None
        ),
        "trainingRows": len(training_x),
        "validationRows": len(validation_x),
        "metrics": validation_metrics,
        "codeVersion": "concept1-batch-retraining-1.0.0",
        "config": {"seed": seed, "splitRatios": split_manifest["ratios"]},
        "datasetVersion": dataset_version,
        "splitManifest": split_manifest,
        "libraryVersions": {"python": platform.python_version(), "pandas": pd.__version__, "numpy": np.__version__, "scikitLearn": sklearn.__version__, "joblib": joblib.__version__},
    }
    model_dir = registry.model_directory(resolved_version)
    if model_dir.exists():
        raise FileExistsError(f"modelVersion already exists: {resolved_version}")
    staging = model_dir.with_name(f".{resolved_version}.staging")
    staging.mkdir(parents=True)
    try:
        save_model_artifact(staging / "churn_pipeline.joblib", pipeline, metadata)
        write_json_atomic(staging / "model_manifest.json", metadata)
        write_json_atomic(staging / "metrics.json", {"validation": validation_metrics, "promotionEvaluation": promotion_metrics, "finalTest": final_metrics})
        write_json_atomic(staging / "promotion_report.json", gate)
        (staging / "_SUCCESS").touch()
        model_dir.parent.mkdir(parents=True, exist_ok=True)
        os.replace(staging, model_dir)
    except BaseException:
        if staging.exists():
            import shutil
            shutil.rmtree(staging)
        raise
    registry.append_event("CANDIDATE_CREATED", resolved_version, dataset_version=dataset_version, details={"promotionMetrics": promotion_metrics})
    final_event = registry.append_event("PROMOTED" if gate["passed"] else "REJECTED", resolved_version, dataset_version=dataset_version, details={"qualityGate": gate})
    return {
        "modelVersion": resolved_version,
        "candidateStatus": final_event["eventType"],
        "qualityGate": gate,
        "metrics": {"validation": validation_metrics, "promotionEvaluation": promotion_metrics, "finalTest": final_metrics},
        "activeModelVersion": (registry.resolve_active() or {}).get("modelVersion"),
        "modelPath": str(model_dir / "churn_pipeline.joblib"),
        "splitManifest": split_manifest,
    }
