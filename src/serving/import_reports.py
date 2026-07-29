from __future__ import annotations

import argparse
import csv
import json
from pathlib import Path
from typing import Any

from src.common.constants import PREDICTION_DETAIL_COLUMNS, RAW_COLUMNS
from src.common.time_utils import utc_now_iso
from src.serving.mongo_repository import (
    PyMongoRepository,
    Repository,
    clean_customer_document,
    customer_document,
    report_document,
)


def import_run(
    cleaned_customers: Path,
    prediction_detail: Path,
    final_report: Path,
    *,
    repository: Repository,
) -> dict[str, int | str]:
    """Import du lieu cua mot run vao repository phuc vu dashboard."""

    with final_report.open("r", encoding="utf-8") as handle:
        report = json.load(handle)
    if not isinstance(report, dict):
        raise ValueError("Final report must be a JSON object")
    raw_run_id = report.get("runId")
    if not isinstance(raw_run_id, str) or not raw_run_id.strip():
        raise ValueError("Final report must contain a non-empty string runId")
    run_id = raw_run_id.strip()
    imported_at = utc_now_iso()
    prepared_report = {**report, "runId": run_id, "importedAt": imported_at}

    cleaned_rows = _read_csv(cleaned_customers, RAW_COLUMNS, "Cleaned customers")
    prediction_rows = _read_csv(
        prediction_detail, PREDICTION_DETAIL_COLUMNS, "Prediction detail"
    )

    prepared_cleaned: list[dict[str, Any]] = []
    for row_number, row in enumerate(cleaned_rows, start=2):
        row_run_id = str(row.get("runId") or "").strip()
        if row_run_id and row_run_id != run_id:
            raise ValueError(
                f"Cleaned customers row {row_number} has runId {row_run_id!r}; "
                f"expected {run_id!r}"
            )
        prepared = {**row, "runId": run_id, "importedAt": imported_at}
        clean_customer_document(prepared)
        prepared_cleaned.append(prepared)

    prepared_predictions: list[dict[str, Any]] = []
    for row_number, row in enumerate(prediction_rows, start=2):
        row_run_id = str(row.get("runId") or "").strip()
        if row_run_id != run_id:
            raise ValueError(
                f"Prediction detail row {row_number} has runId {row_run_id!r}; "
                f"expected {run_id!r}"
            )
        prepared = {**row, "runId": run_id}
        customer_document(prepared)
        prepared_predictions.append(prepared)

    # Builders tren xac nhan toan bo input truoc khi repository bat dau ghi.
    report_document(prepared_report)
    for row in prepared_cleaned:
        repository.upsert_clean_customer(row)
    for row in prepared_predictions:
        repository.upsert_customer(row)
    repository.upsert_report(prepared_report)

    return {
        "status": "SUCCESS",
        "runId": run_id,
        "cleanedCustomersUpserted": len(prepared_cleaned),
        "predictionsUpserted": len(prepared_predictions),
        "reportsUpserted": 1,
        # Giu ten cu de cac script dang dung importer khong bi vo.
        "customersUpserted": len(prepared_predictions),
    }


def _read_csv(path: Path, required_columns: list[str], label: str) -> list[dict[str, str]]:
    with path.open("r", encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle)
        fieldnames = reader.fieldnames or []
        missing = [column for column in required_columns if column not in fieldnames]
        if missing:
            raise ValueError(f"{label} CSV missing columns: {', '.join(missing)}")
        duplicates = sorted(
            {column for column in fieldnames if fieldnames.count(column) > 1}
        )
        if duplicates:
            raise ValueError(f"{label} CSV has duplicate columns: {', '.join(duplicates)}")
        rows = list(reader)

    for row_number, row in enumerate(rows, start=2):
        if None in row or any(value is None for value in row.values()):
            raise ValueError(f"{label} CSV row {row_number} does not match its header")
    return rows


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Import bao cao vao MongoDB de xem bang Compass"
    )
    parser.add_argument("--cleaned-customers", required=True, type=Path)
    parser.add_argument("--prediction-detail", required=True, type=Path)
    parser.add_argument("--final-report", required=True, type=Path)
    parser.add_argument("--mongo-uri", required=True)
    parser.add_argument("--database", required=True)
    args = parser.parse_args(argv)
    repository = PyMongoRepository(args.mongo_uri, args.database)
    result = import_run(
        args.cleaned_customers,
        args.prediction_detail,
        args.final_report,
        repository=repository,
    )
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
