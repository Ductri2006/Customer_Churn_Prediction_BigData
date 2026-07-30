from __future__ import annotations


def partition_for(record_type: str) -> int:
    """TRAIN đi logical reducer R0, TEST đi logical reducer R1."""

    if record_type == "TRAIN":
        return 0
    if record_type == "TEST":
        return 1
    raise ValueError(f"Record type không hỗ trợ: {record_type!r}")
