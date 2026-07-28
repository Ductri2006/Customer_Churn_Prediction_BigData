from __future__ import annotations


_PARTITIONS = {"RESULT": 0, "RISK": 1, "DETAIL": 2}


def partition_for(group: str) -> int:
    try:
        return _PARTITIONS[group]
    except KeyError as exc:
        raise ValueError(f"Unsupported JT-C2 group: {group!r}") from exc
