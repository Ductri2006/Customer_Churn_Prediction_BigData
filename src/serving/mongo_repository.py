from __future__ import annotations

from copy import deepcopy
from typing import Any, Protocol


def customer_document(row: dict[str, Any]) -> dict[str, Any]:
    """Tao document co khoa on dinh ``runId:customerID`` de upsert an toan."""

    run_id = str(row.get("runId") or "").strip()
    customer_id = str(row.get("customerID") or "").strip()
    if not run_id or not customer_id:
        raise ValueError("Customer document can runId va customerID")
    return {"_id": f"{run_id}:{customer_id}", **deepcopy(row)}


def report_document(report: dict[str, Any]) -> dict[str, Any]:
    """Dung runId lam khoa report vi moi run chi co mot final report."""

    run_id = str(report.get("runId") or "").strip()
    if not run_id:
        raise ValueError("Report document can runId")
    return {"_id": run_id, **deepcopy(report)}


class Repository(Protocol):
    def upsert_customer(self, row: dict[str, Any]) -> None: ...
    def upsert_report(self, report: dict[str, Any]) -> None: ...
    def list_runs(self) -> list[dict[str, Any]]: ...
    def get_summary(self, run_id: str) -> dict[str, Any] | None: ...
    def search_customers(
        self, run_id: str, filters: dict[str, str]
    ) -> list[dict[str, Any]]: ...


class InMemoryRepository:
    """Repository nhe de unit/integration test khong can MongoDB dang chay."""

    def __init__(self) -> None:
        self._customers: dict[str, dict[str, Any]] = {}
        self._reports: dict[str, dict[str, Any]] = {}

    def upsert_customer(self, row: dict[str, Any]) -> None:
        document = customer_document(row)
        self._customers[str(document["_id"])] = document

    def upsert_report(self, report: dict[str, Any]) -> None:
        document = report_document(report)
        self._reports[str(document["_id"])] = document

    def list_runs(self) -> list[dict[str, Any]]:
        return [deepcopy(self._reports[key]) for key in sorted(self._reports, reverse=True)]

    def get_summary(self, run_id: str) -> dict[str, Any] | None:
        value = self._reports.get(run_id)
        return deepcopy(value) if value is not None else None

    def search_customers(
        self, run_id: str, filters: dict[str, str]
    ) -> list[dict[str, Any]]:
        rows = [
            deepcopy(row)
            for row in self._customers.values()
            if row.get("runId") == run_id
        ]
        query = filters.get("q", "").strip().lower()
        if query:
            rows = [
                row
                for row in rows
                if query in str(row.get("customerID", "")).lower()
            ]
        for field in (
            "prediction",
            "riskLevel",
            "Contract",
            "InternetService",
            "PaymentMethod",
        ):
            expected = filters.get(field, "").strip()
            if expected:
                rows = [row for row in rows if str(row.get(field, "")) == expected]
        rows.sort(key=lambda row: str(row.get("customerID", "")))
        return rows


class PyMongoRepository:
    """Repository dung MongoDB server ma MongoDB Compass dang ket noi."""

    def __init__(
        self,
        uri: str = "mongodb://localhost:27017",
        database: str = "customer_churn",
    ) -> None:
        try:
            from pymongo import ASCENDING, MongoClient
        except ImportError as error:
            raise RuntimeError(
                "Chua cai pymongo. Hay chay: pip install pymongo"
            ) from error
        self._client = MongoClient(uri, serverSelectionTimeoutMS=5000)
        self._client.admin.command("ping")
        self._database = self._client[database]
        self._customers = self._database["prediction_details"]
        self._reports = self._database["evaluation_reports"]
        self._customers.create_index(
            [("runId", ASCENDING), ("customerID", ASCENDING)], unique=True
        )
        self._reports.create_index("runId", unique=True)

    def upsert_customer(self, row: dict[str, Any]) -> None:
        document = customer_document(row)
        self._customers.replace_one({"_id": document["_id"]}, document, upsert=True)

    def upsert_report(self, report: dict[str, Any]) -> None:
        document = report_document(report)
        self._reports.replace_one({"_id": document["_id"]}, document, upsert=True)

    def list_runs(self) -> list[dict[str, Any]]:
        return list(self._reports.find({}, {"_id": 0}).sort("runId", -1))

    def get_summary(self, run_id: str) -> dict[str, Any] | None:
        return self._reports.find_one({"runId": run_id}, {"_id": 0})

    def search_customers(
        self, run_id: str, filters: dict[str, str]
    ) -> list[dict[str, Any]]:
        query: dict[str, Any] = {"runId": run_id}
        customer_query = filters.get("q", "").strip()
        if customer_query:
            query["customerID"] = {"$regex": customer_query, "$options": "i"}
        for field in (
            "prediction",
            "riskLevel",
            "Contract",
            "InternetService",
            "PaymentMethod",
        ):
            value = filters.get(field, "").strip()
            if value:
                query[field] = value
        return list(
            self._customers.find(query, {"_id": 0}).sort("customerID", 1).limit(1000)
        )
