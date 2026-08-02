from __future__ import annotations

import csv
import hashlib
from dataclasses import dataclass
from pathlib import Path

from src.common.constants import BATCH_REQUIRED_COLUMNS, RAW_COLUMNS, TARGET_COLUMN


@dataclass(frozen=True)
class CsvInspection:
    label_mode: str
    columns: tuple[str, ...]
    row_count: int
    customer_ids: tuple[str, ...]
    sha256: str


def inspect_csv(path: Path) -> CsvInspection:
    if not path.is_file():
        raise FileNotFoundError(f"CSV input does not exist: {path}")
    digest = hashlib.sha256()
    with path.open("rb") as source:
        for chunk in iter(lambda: source.read(1024 * 1024), b""):
            digest.update(chunk)

    with path.open("r", encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle)
        if reader.fieldnames is None:
            raise ValueError("CSV has no header")
        columns = tuple(reader.fieldnames)
        column_set = set(columns)
        labeled = TARGET_COLUMN in column_set
        expected = set(RAW_COLUMNS if labeled else BATCH_REQUIRED_COLUMNS)
        missing = sorted(expected - column_set)
        extra = sorted(column_set - expected)
        if missing or extra or len(columns) != len(expected):
            raise ValueError(
                f"CSV schema mismatch; missing={missing}, extra={extra}, "
                f"columnCount={len(columns)}, expected={len(expected)}"
            )
        seen: set[str] = set()
        customer_ids: list[str] = []
        duplicate_ids: set[str] = set()
        for row_number, row in enumerate(reader, start=2):
            customer_id = str(row.get("customerID") or "").strip()
            if not customer_id:
                raise ValueError(f"customerID is empty at row {row_number}")
            if customer_id in seen:
                duplicate_ids.add(customer_id)
            seen.add(customer_id)
            customer_ids.append(customer_id)
    if duplicate_ids:
        preview = sorted(duplicate_ids)[:10]
        raise ValueError(f"duplicate customerID values in CSV: {preview}")
    return CsvInspection(
        label_mode="LABELED" if labeled else "UNLABELED",
        columns=columns,
        row_count=len(customer_ids),
        customer_ids=tuple(customer_ids),
        sha256=digest.hexdigest(),
    )
