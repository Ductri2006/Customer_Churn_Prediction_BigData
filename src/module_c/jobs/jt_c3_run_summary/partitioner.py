from __future__ import annotations

import hashlib


def partition_for(run_id: str, reducer_count: int = 1) -> int:
    if reducer_count < 1:
        raise ValueError("reducer_count must be positive")
    digest = hashlib.sha256(run_id.encode("utf-8")).digest()
    return int.from_bytes(digest[:8], "big") % reducer_count
