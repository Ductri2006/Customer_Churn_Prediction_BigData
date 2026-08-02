from __future__ import annotations

import hashlib
from pathlib import Path


def customer_id_hash(customer_id: str) -> str:
    return hashlib.sha256(customer_id.encode("utf-8")).hexdigest()


def find_historical_collisions(
    output_root: Path, customer_ids: tuple[str, ...]
) -> list[str]:
    """Best-effort local collision warning; existing datasets stay immutable."""

    incoming = {customer_id_hash(value): value for value in customer_ids}
    collisions: set[str] = set()
    datasets_root = output_root / "datasets"
    if not datasets_root.is_dir():
        return []
    for index_path in datasets_root.glob("*/quality/customer_ids.sha256"):
        with index_path.open("r", encoding="ascii") as handle:
            for line in handle:
                hashed = line.strip()
                if hashed in incoming:
                    collisions.add(incoming[hashed])
    return sorted(collisions)
