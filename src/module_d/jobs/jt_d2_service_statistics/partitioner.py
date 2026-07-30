from __future__ import annotations


def partition_for(dimension: str) -> int:
    """Dinh tuyen ba chieu vao ba reducer logic."""

    try:
        return {"Contract": 0, "InternetService": 1, "PaymentMethod": 2}[dimension]
    except KeyError as exc:
        raise ValueError(f"Dimension khong hop le: {dimension!r}") from exc
