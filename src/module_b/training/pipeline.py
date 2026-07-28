from __future__ import annotations

from typing import Any

import numpy as np
import pandas as pd
from sklearn.compose import ColumnTransformer
from sklearn.impute import SimpleImputer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import (
    accuracy_score,
    confusion_matrix,
    f1_score,
    precision_score,
    recall_score,
)
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler

from src.common.constants import CATEGORICAL_COLUMNS, NUMERIC_COLUMNS
from src.common.exceptions import ContractError


def build_training_pipeline(
    *,
    random_state: int,
    max_iter: int,
    class_weight: str | dict[int, float] | None,
) -> Pipeline:
    numeric_pipeline = Pipeline(
        steps=[
            ("imputer", SimpleImputer(strategy="median")),
            ("scaler", StandardScaler()),
        ]
    )
    categorical_pipeline = Pipeline(
        steps=[
            ("imputer", SimpleImputer(strategy="most_frequent")),
            (
                "one_hot",
                OneHotEncoder(handle_unknown="ignore", sparse_output=True),
            ),
        ]
    )
    preprocessor = ColumnTransformer(
        transformers=[
            ("numeric", numeric_pipeline, NUMERIC_COLUMNS),
            ("categorical", categorical_pipeline, CATEGORICAL_COLUMNS),
        ],
        remainder="drop",
        verbose_feature_names_out=True,
    )
    classifier = LogisticRegression(
        random_state=random_state,
        max_iter=max_iter,
        class_weight=class_weight,
        solver="liblinear",
    )
    return Pipeline(
        steps=[
            ("preprocessor", preprocessor),
            ("classifier", classifier),
        ]
    )


def normalize_target(values: pd.Series) -> np.ndarray:
    normalized = values.astype("string").str.strip().str.lower()
    mapping = {"yes": 1, "no": 0, "1": 1, "0": 0}
    invalid = sorted(set(normalized.dropna()) - set(mapping))
    if invalid or normalized.isna().any():
        raise ContractError(f"Churn contains invalid labels: {invalid or ['<missing>']}")
    return normalized.map(mapping).to_numpy(dtype=int)


def choose_threshold(
    y_true: np.ndarray,
    probabilities: np.ndarray,
    strategy: str,
    fixed_threshold: float,
) -> tuple[float, str]:
    if strategy == "fixed":
        if not 0.0 <= fixed_threshold <= 1.0:
            raise ContractError("fixed_threshold must be between 0 and 1")
        return float(fixed_threshold), "Fixed threshold supplied by training config."
    if strategy != "maximize_f1":
        raise ContractError(
            "threshold_strategy must be either 'maximize_f1' or 'fixed'"
        )

    candidates = np.unique(
        np.concatenate(
            (
                np.linspace(0.05, 0.95, 91),
                probabilities,
                np.array([0.5]),
            )
        )
    )
    scored: list[tuple[float, float, float]] = []
    for threshold in candidates:
        predicted = (probabilities >= threshold).astype(int)
        score = f1_score(y_true, predicted, zero_division=0)
        scored.append((float(score), -abs(float(threshold) - 0.5), float(threshold)))
    best_f1, _, best_threshold = max(scored)
    reason = (
        "Selected on the validation split to maximize F1; "
        f"validation F1={best_f1:.6f}. Ties prefer the threshold closest to 0.5."
    )
    return best_threshold, reason


def calculate_metrics(
    y_true: np.ndarray,
    probabilities: np.ndarray,
    threshold: float,
) -> dict[str, Any]:
    predicted = (probabilities >= threshold).astype(int)
    tn, fp, fn, tp = confusion_matrix(y_true, predicted, labels=[0, 1]).ravel()
    return {
        "threshold": float(threshold),
        "accuracy": float(accuracy_score(y_true, predicted)),
        "precision": float(precision_score(y_true, predicted, zero_division=0)),
        "recall": float(recall_score(y_true, predicted, zero_division=0)),
        "f1": float(f1_score(y_true, predicted, zero_division=0)),
        "confusionMatrix": {
            "tn": int(tn),
            "fp": int(fp),
            "fn": int(fn),
            "tp": int(tp),
        },
        "evaluatedRows": int(len(y_true)),
    }
