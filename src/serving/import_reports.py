from __future__ import annotations

import argparse
import csv
import json
from pathlib import Path

from src.serving.mongo_repository import PyMongoRepository


def import_run(
    prediction_detail: Path,
    final_report: Path,
    *,
    mongo_uri: str,
    database: str,
) -> dict[str, int | str]:
    """Upsert prediction detail va final report de xem bang MongoDB Compass."""

    with final_report.open("r", encoding="utf-8") as handle:
        report = json.load(handle)
    repository = PyMongoRepository(mongo_uri, database)
    repository.upsert_report(report)
    customer_count = 0
    with prediction_detail.open("r", encoding="utf-8-sig", newline="") as handle:
        for row in csv.DictReader(handle):
            repository.upsert_customer(row)
            customer_count += 1
    return {
        "status": "SUCCESS",
        "runId": str(report["runId"]),
        "customersUpserted": customer_count,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Import bao cao vao MongoDB de xem bang Compass"
    )
    parser.add_argument("--prediction-detail", required=True, type=Path)
    parser.add_argument("--final-report", required=True, type=Path)
    parser.add_argument("--mongo-uri", default="mongodb://localhost:27017")
    parser.add_argument("--database", default="customer_churn")
    args = parser.parse_args(argv)
    result = import_run(
        args.prediction_detail,
        args.final_report,
        mongo_uri=args.mongo_uri,
        database=args.database,
    )
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
