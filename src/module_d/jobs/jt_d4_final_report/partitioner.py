from __future__ import annotations


def partition_for(run_id: str) -> int:
    """Dua cac report cung runId ve cung reducer D4."""

    if not str(run_id).strip():
        raise ValueError("runId khong duoc rong")
    return 0
