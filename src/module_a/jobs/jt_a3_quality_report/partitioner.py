from __future__ import annotations


def partition_for(run_id: str, reducer_count: int = 1) -> int:
    """Mọi quality metric của một run đi cùng reducer."""

    if reducer_count < 1:
        raise ValueError("reducer_count phải >= 1")
    return hash(run_id) % reducer_count
