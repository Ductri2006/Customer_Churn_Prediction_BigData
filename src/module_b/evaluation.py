from __future__ import annotations

import hashlib
import math
from typing import Any

import numpy as np
import pandas as pd

from src.common.constants import ID_COLUMN, TARGET_COLUMN


SPLIT_RATIOS = {
    "training": 0.56,
    "validation": 0.14,
    "promotionEvaluation": 0.10,
    "finalTest": 0.20,
}


def deterministic_stratified_split(
    frame: pd.DataFrame, *, seed: str
) -> tuple[dict[str, pd.DataFrame], dict[str, Any]]:
    """Stable hash sort inside each real Churn class, then exact slices."""

    if frame[ID_COLUMN].duplicated().any():
        raise ValueError("dataset contains duplicate customerID values")
    split_indices: dict[str, list[int]] = {name: [] for name in SPLIT_RATIOS}
    class_counts: dict[str, dict[str, int]] = {}
    for label, group in frame.groupby(TARGET_COLUMN, sort=True):
        ordered = sorted(
            group.index,
            key=lambda index: hashlib.sha256(
                f"{seed}|{frame.at[index, ID_COLUMN]}".encode("utf-8")
            ).hexdigest(),
        )
        size = len(ordered)
        training_end = math.floor(size * 0.56)
        validation_end = math.floor(size * 0.70)
        promotion_end = math.floor(size * 0.80)
        slices = {
            "training": ordered[:training_end],
            "validation": ordered[training_end:validation_end],
            "promotionEvaluation": ordered[validation_end:promotion_end],
            "finalTest": ordered[promotion_end:],
        }
        class_counts[str(label)] = {}
        for name, indices in slices.items():
            split_indices[name].extend(indices)
            class_counts[str(label)][name] = len(indices)
    splits = {
        name: frame.loc[indices].sort_values(ID_COLUMN).reset_index(drop=True)
        for name, indices in split_indices.items()
    }
    id_sets = {name: set(part[ID_COLUMN]) for name, part in splits.items()}
    names = list(id_sets)
    for index, left in enumerate(names):
        for right in names[index + 1 :]:
            if id_sets[left] & id_sets[right]:
                raise RuntimeError(f"customerID overlap between {left} and {right}")
    manifest = {
        "seed": seed,
        "ratios": SPLIT_RATIOS,
        "rows": {name: len(part) for name, part in splits.items()},
        "classCounts": class_counts,
    }
    return splits, manifest


def prepare_features(frame: pd.DataFrame, feature_columns: list[str], numeric_columns: list[str], categorical_columns: list[str]) -> pd.DataFrame:
    features = frame[feature_columns].copy()
    for column in numeric_columns:
        features[column] = pd.to_numeric(
            features[column].replace("", np.nan), errors="coerce"
        )
        invalid = frame[column].astype("string").str.strip().ne("") & features[column].isna()
        if invalid.any():
            raise ValueError(f"invalid numeric values in {column}")
    for column in categorical_columns:
        features[column] = features[column].replace("", np.nan)
    return features
