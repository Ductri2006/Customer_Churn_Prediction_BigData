from __future__ import annotations


def partition_for(dimension: str) -> int:
    """Dinh tuyen tenure va riskLevel vao reducer logic tuong ung."""

    try:
        return {"tenure": 0, "riskLevel": 1}[dimension]
    except KeyError as exc:
        raise ValueError(f"Dimension khong hop le: {dimension!r}") from exc
