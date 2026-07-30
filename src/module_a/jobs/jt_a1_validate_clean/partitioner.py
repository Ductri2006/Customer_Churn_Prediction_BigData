from __future__ import annotations


_PARTITIONS = {
    "VALID": 0,
    "REJECTED": 1,
    "ERROR_COUNTER": 2,
}


def partition_for(record_type: str) -> int:
    """Trả logical reducer: VALID=R0, REJECTED=R1, counter=R2."""

    try:
        return _PARTITIONS[record_type]
    except KeyError as exc:
        raise ValueError(f"Record type không hỗ trợ: {record_type!r}") from exc
