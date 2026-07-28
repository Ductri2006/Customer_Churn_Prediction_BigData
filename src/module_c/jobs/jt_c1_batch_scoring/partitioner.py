from __future__ import annotations

import hashlib


def partition_for(record_type: str, key: str, reducer_count: int = 3) -> int:
    if reducer_count < 2:
        raise ValueError("JT-C1 requires at least two logical reducer partitions")
    if record_type == "REJECTED":
        return 1
    if record_type == "SCORED":
        digest = hashlib.sha256(key.encode("utf-8")).digest()
        return int.from_bytes(digest[:8], "big") % reducer_count
    raise ValueError(f"Unsupported JT-C1 record type: {record_type!r}")
