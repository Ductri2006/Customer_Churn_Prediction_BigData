from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from src.common.data_contracts import RowValidationError, normalize_raw_row


def map_row(row: Mapping[str, Any], *, row_number: int) -> list[dict[str, Any]]:
    """Mô phỏng một Map Task: một dòng vào, một hoặc hai record đi ra.

    Dòng hợp lệ tạo record VALID. Dòng lỗi tạo REJECTED để lưu dữ liệu gốc và
    ERROR_COUNTER để Combiner/Reducer đếm nguyên nhân lỗi mà không dừng job.
    """

    try:
        normalized = normalize_raw_row(row, row_number=row_number)
    except RowValidationError as exc:
        reason = exc.reason
        return [
            {
                "recordType": "REJECTED",
                "key": reason,
                "rowNumber": row_number,
                "customerID": str(row.get("customerID") or "").strip(),
                "errorReason": reason,
                "rawRecord": dict(row),
            },
            {
                "recordType": "ERROR_COUNTER",
                "key": reason,
                "count": 1,
            },
        ]

    return [
        {
            "recordType": "VALID",
            "key": normalized["customerID"],
            "rowNumber": row_number,
            "row": normalized,
            "rawRecord": dict(row),
        }
    ]
