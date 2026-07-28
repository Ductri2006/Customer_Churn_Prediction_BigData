from __future__ import annotations


def partition_for(record_type: str, key: str, reducer_count: int = 3) -> int:
    if reducer_count < 2:
        raise ValueError("JT-C1 requires at least two logical reducer partitions")
    if record_type == "REJECTED":
        return 1
    if record_type == "SCORED":
        return hash(key) % reducer_count
    raise ValueError(f"Unsupported JT-C1 record type: {record_type!r}")
