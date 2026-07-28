from __future__ import annotations

import argparse
import csv
from datetime import datetime, timezone
import json
from pathlib import Path

from src.serving.mongo_repository import PyMongoRepository, Repository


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
    run_id = str(report.get("runId") or "").strip()
    if not run_id:
        raise ValueError("Final report can runId")

    imported_at = datetime.now(timezone.utc).isoformat()
    cleaned_count = 0
    with cleaned_customers.open("r", encoding="utf-8-sig", newline="") as handle:
        for row in csv.DictReader(handle):
            repository.upsert_clean_customer(
                {**row, "runId": run_id, "importedAt": imported_at}
            )
            cleaned_count += 1

    prediction_count = 0
    with prediction_detail.open("r", encoding="utf-8-sig", newline="") as handle:
        for row in csv.DictReader(handle):
            repository.upsert_customer(row)
            prediction_count += 1
    repository.upsert_report(report)

    return {
        "status": "SUCCESS",
        "runId": run_id,
        "cleanedCustomersUpserted": cleaned_count,
        "predictionsUpserted": prediction_count,
        "reportsUpserted": 1,
        # Giu ten cu de cac script dang dung importer khong bi vo.
        "customersUpserted": prediction_count,
    }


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
