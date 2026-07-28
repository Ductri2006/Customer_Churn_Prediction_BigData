from __future__ import annotations


def partition_for(outcome: str) -> int:
    """Dua tat ca outcome ve mot reducer de tao mot confusion matrix duy nhat."""

    if outcome not in {"TP", "FP", "TN", "FN", "UNLABELED"}:
        raise ValueError(f"Outcome khong hop le: {outcome!r}")
    return 0
