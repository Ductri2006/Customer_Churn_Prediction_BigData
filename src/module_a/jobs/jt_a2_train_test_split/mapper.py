from __future__ import annotations

import hashlib
from collections.abc import Mapping
from typing import Any


def split_bucket(customer_id: str) -> int:
    """Đưa customerID vào bucket 0-99, ổn định trên mọi máy và mọi lần chạy."""

    digest = hashlib.sha256(customer_id.encode("utf-8")).hexdigest()
    return int(digest, 16) % 100


def map_row(
    row: Mapping[str, Any],
    *,
    test_percentage: int = 20,
) -> dict[str, Any]:
    """Gắn record vào TEST nếu bucket nhỏ hơn tỷ lệ test, ngược lại TRAIN."""

    if not 0 < test_percentage < 100:
        raise ValueError("test_percentage phải nằm trong khoảng 1-99")
    customer_id = str(row.get("customerID") or "").strip()
    if not customer_id:
        raise ValueError("customerID không được rỗng khi chia TRAIN/TEST")
    bucket = split_bucket(customer_id)
    record_type = "TEST" if bucket < test_percentage else "TRAIN"
    return {
        "recordType": record_type,
        "key": customer_id,
        "bucket": bucket,
        "row": dict(row),
    }
