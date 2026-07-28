from __future__ import annotations

from collections.abc import Iterable, Mapping
from typing import Any

from src.module_c.jobs.jt_c1_batch_scoring.mapper import rejected_record


def deduplicate_scored_rows(
    scored_rows: Iterable[Mapping[str, Any]],
    *,
    original_rows: Mapping[int, Mapping[str, Any]],
    run_id: str,
    model_version: str,
    processed_at: str,
    source_file: str,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Reduce by customerID, preserving the first row and rejecting duplicates."""
    accepted: list[dict[str, Any]] = []
    duplicates: list[dict[str, Any]] = []
    seen: set[str] = set()
    for source in scored_rows:
        row = dict(source)
        customer_id = str(row["customerID"])
        row_number = int(row.pop("_rowNumber"))
        if customer_id in seen:
            duplicates.append(
                rejected_record(
                    original_rows[row_number],
                    reason="duplicate customerID in batch",
                    run_id=run_id,
                    model_version=model_version,
                    processed_at=processed_at,
                    source_file=source_file,
                    row_number=row_number,
                )
            )
            continue
        seen.add(customer_id)
        accepted.append(row)
    return accepted, duplicates
