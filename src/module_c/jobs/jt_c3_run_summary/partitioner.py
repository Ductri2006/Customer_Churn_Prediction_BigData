from __future__ import annotations


def partition_for(run_id: str, reducer_count: int = 1) -> int:
    if reducer_count < 1:
        raise ValueError("reducer_count must be positive")
    return hash(run_id) % reducer_count
