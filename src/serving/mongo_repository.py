from __future__ import annotations

from copy import deepcopy
import re
from typing import Any, Protocol


def customer_document(row: dict[str, Any]) -> dict[str, Any]:
    """Build the legacy batch prediction document."""

    run_id = str(row.get("runId") or "").strip()
    customer_id = str(row.get("customerID") or "").strip()
    if not run_id or not customer_id:
        raise ValueError("Customer document can runId va customerID")
    return {**deepcopy(row), "_id": f"{run_id}:{customer_id}"}


def clean_customer_document(row: dict[str, Any]) -> dict[str, Any]:
    run_id = str(row.get("runId") or "").strip()
    customer_id = str(row.get("customerID") or "").strip()
    if not run_id or not customer_id:
        raise ValueError("Clean customer cần runId và customerID")
    return {**deepcopy(row), "_id": f"{run_id}:{customer_id}"}


def report_document(report: dict[str, Any]) -> dict[str, Any]:
    run_id = str(report.get("runId") or "").strip()
    if not run_id:
        raise ValueError("Report document can runId")
    return {**deepcopy(report), "_id": run_id}


def web_prediction_document(row: dict[str, Any]) -> dict[str, Any]:
    request_id = str(row.get("requestId") or "").strip()
    if not request_id:
        raise ValueError("Web prediction cần requestId")
    return {**deepcopy(row), "_id": request_id}


def upload_job_document(row: dict[str, Any]) -> dict[str, Any]:
    upload_id = str(row.get("uploadId") or "").strip()
    if not upload_id:
        raise ValueError("Upload job cần uploadId")
    return {**deepcopy(row), "_id": upload_id}


_PREDICTION_FIELDS = (
    "requestId",
    "source",
    "modelVersion",
    "probability",
    "prediction",
    "riskLevel",
    "featureSnapshot",
    "createdAt",
)
_FILTER_FIELDS = (
    "prediction",
    "riskLevel",
    "Churn",
    "Contract",
    "InternetService",
    "PaymentMethod",
)
_RISK_LEVELS = ("HIGH", "MEDIUM", "LOW")


class Repository(Protocol):
    def upsert_customer(self, row: dict[str, Any]) -> None: ...
    def upsert_clean_customer(self, row: dict[str, Any]) -> None: ...
    def upsert_report(self, report: dict[str, Any]) -> None: ...
    def save_web_prediction(self, row: dict[str, Any]) -> None: ...
    def get_web_prediction(self, request_id: str) -> dict[str, Any] | None: ...
    def delete_web_predictions_by_upload(self, upload_id: str) -> None: ...
    def save_upload_job(self, row: dict[str, Any]) -> None: ...
    def get_upload_job(self, upload_id: str) -> dict[str, Any] | None: ...
    def list_runs(self) -> list[dict[str, Any]]: ...
    def get_summary(self, run_id: str) -> dict[str, Any] | None: ...
    def get_overview(self, run_id: str) -> dict[str, Any]: ...
    def get_dashboard(self, run_id: str) -> dict[str, Any]: ...
    def search_customers(self, run_id: str, filters: dict[str, str]) -> list[dict[str, Any]]: ...
    def search_serving_customers(self, run_id: str, filters: dict[str, str]) -> list[dict[str, Any]]: ...


class InMemoryRepository:
    """Small repository used by unit and integration tests without MongoDB."""

    def __init__(self) -> None:
        self._cleaned_customers: dict[str, dict[str, Any]] = {}
        self._customers: dict[str, dict[str, Any]] = {}
        self._reports: dict[str, dict[str, Any]] = {}
        self._web_predictions: dict[str, dict[str, Any]] = {}
        self._upload_jobs: dict[str, dict[str, Any]] = {}

    def upsert_customer(self, row: dict[str, Any]) -> None:
        document = customer_document(row)
        self._customers[str(document["_id"])] = document

    def upsert_clean_customer(self, row: dict[str, Any]) -> None:
        document = clean_customer_document(row)
        self._cleaned_customers[str(document["_id"])] = document

    def upsert_report(self, report: dict[str, Any]) -> None:
        document = report_document(report)
        self._reports[str(document["_id"])] = document

    def save_web_prediction(self, row: dict[str, Any]) -> None:
        document = web_prediction_document(row)
        self._web_predictions[str(document["_id"])] = document

    def get_web_prediction(self, request_id: str) -> dict[str, Any] | None:
        value = self._web_predictions.get(str(request_id))
        return _public_document(value) if value is not None else None

    def delete_web_predictions_by_upload(self, upload_id: str) -> None:
        matching = [
            request_id
            for request_id, row in self._web_predictions.items()
            if str(row.get("uploadId", "")) == str(upload_id)
        ]
        for request_id in matching:
            del self._web_predictions[request_id]

    def save_upload_job(self, row: dict[str, Any]) -> None:
        document = upload_job_document(row)
        self._upload_jobs[str(document["_id"])] = document

    def get_upload_job(self, upload_id: str) -> dict[str, Any] | None:
        value = self._upload_jobs.get(str(upload_id))
        return _public_document(value) if value is not None else None

    def list_runs(self) -> list[dict[str, Any]]:
        reports = [deepcopy(self._reports[key]) for key in sorted(self._reports, reverse=True)]
        uploads = [
            {
                "runId": row["uploadId"],
                "modelVersion": row.get("modelVersion", ""),
                "status": row.get("status", ""),
                "source": "UPLOAD",
                "originalFilename": row.get("originalFilename", ""),
                "createdAt": row.get("createdAt"),
            }
            for row in self._upload_jobs.values()
            if row.get("status") in {"SUCCESS", "PARTIAL_SUCCESS"}
        ]
        return uploads + reports

    def get_summary(self, run_id: str) -> dict[str, Any] | None:
        value = self._reports.get(run_id)
        if value is not None:
            return deepcopy(value)
        job = self._upload_jobs.get(run_id)
        if job is None:
            return None
        rows = [row for row in self._web_predictions.values() if row.get("uploadId") == run_id]
        return _upload_dashboard(job, rows)["report"]

    def get_overview(self, run_id: str) -> dict[str, Any]:
        if run_id in self._upload_jobs:
            job = self._upload_jobs[run_id]
            rows = [row for row in self._web_predictions.values() if row.get("uploadId") == run_id]
            return _upload_dashboard(job, rows)["overview"]
        cleaned = [row for row in self._cleaned_customers.values() if row.get("runId") == run_id]
        total = len(cleaned)
        churned = sum(1 for row in cleaned if str(row.get("Churn", "")).strip().casefold() == "yes")
        risk_counts = {level: 0 for level in _RISK_LEVELS}
        for row in self._customers.values():
            if row.get("runId") == run_id and row.get("riskLevel") in risk_counts:
                risk_counts[str(row["riskLevel"])] += 1
        return {
            "runId": run_id,
            "totalCustomers": total,
            "actualChurned": churned,
            "actualStayed": total - churned,
            "actualChurnRate": round(churned / total, 6) if total else 0.0,
            "scoredCustomers": sum(risk_counts.values()),
            "riskCounts": {level: risk_counts[level] for level in _RISK_LEVELS},
        }

    def get_dashboard(self, run_id: str) -> dict[str, Any]:
        if run_id in self._upload_jobs:
            rows = [row for row in self._web_predictions.values() if row.get("uploadId") == run_id]
            return _upload_dashboard(self._upload_jobs[run_id], rows)
        report = self.get_summary(run_id)
        public_report = _public_document(report) if report is not None else None
        evaluation = deepcopy(public_report.get("evaluation", {})) if public_report else {}
        return {
            "runId": run_id,
            "overview": self.get_overview(run_id),
            "evaluation": evaluation,
            "report": public_report,
        }

    def search_customers(self, run_id: str, filters: dict[str, str]) -> list[dict[str, Any]]:
        rows = [deepcopy(row) for row in self._customers.values() if row.get("runId") == run_id]
        rows = _apply_filters(rows, filters)
        rows.sort(key=lambda row: str(row.get("customerID", "")))
        return rows[:1000]

    def search_serving_customers(self, run_id: str, filters: dict[str, str]) -> list[dict[str, Any]]:
        if run_id in self._upload_jobs:
            rows = [
                _upload_search_row(run_id, row)
                for row in self._web_predictions.values()
                if row.get("uploadId") == run_id
            ]
            rows = _apply_filters(rows, filters)
            rows.sort(key=lambda row: str(row.get("customerID", "")))
            return rows[:1000]
        predictions = {
            str(row.get("customerID")): row
            for row in self._customers.values()
            if row.get("runId") == run_id
        }
        rows: list[dict[str, Any]] = []
        for source in self._cleaned_customers.values():
            if source.get("runId") != run_id:
                continue
            row = deepcopy(source)
            row.pop("_id", None)
            row.update({field: "" for field in _PREDICTION_FIELDS})
            prediction = predictions.get(str(row.get("customerID")))
            if prediction:
                row.update({key: deepcopy(value) for key, value in prediction.items() if key != "_id"})
            rows.append(row)
        rows = _apply_filters(rows, filters)
        rows.sort(key=lambda row: str(row.get("customerID", "")))
        return rows[:1000]


def _apply_filters(rows: list[dict[str, Any]], filters: dict[str, str]) -> list[dict[str, Any]]:
    query = str(filters.get("q", "")).strip().casefold()
    if query:
        rows = [row for row in rows if query in str(row.get("customerID", "")).casefold()]
    for field in _FILTER_FIELDS:
        expected = str(filters.get(field, "")).strip()
        if expected:
            rows = [row for row in rows if str(row.get(field, "")) == expected]
    return rows


def _public_document(document: dict[str, Any]) -> dict[str, Any]:
    value = deepcopy(document)
    value.pop("_id", None)
    return value


def _upload_feature(row: dict[str, Any], name: str) -> Any:
    snapshot = row.get("featureSnapshot")
    if isinstance(snapshot, dict) and name in snapshot:
        return snapshot.get(name)
    return row.get(name, "")


def _upload_dashboard(job: dict[str, Any], rows: list[dict[str, Any]]) -> dict[str, Any]:
    run_id = str(job.get("uploadId", ""))
    model_version = str(job.get("modelVersion", ""))
    labeled = [
        row for row in rows if str(row.get("actual", "")).strip().casefold() in {"yes", "no"}
    ]
    use_actual = bool(labeled)
    churned = sum(
        1
        for row in (labeled if use_actual else rows)
        if (
            str(row.get("actual", "")).strip().casefold() == "yes"
            if use_actual
            else str(row.get("prediction", "")).strip().upper() == "CHURN"
        )
    )
    scored = len(rows)
    overview = {
        "runId": run_id,
        "totalCustomers": int(job.get("totalRows", scored)),
        "actualChurned": churned,
        "actualStayed": max(scored - churned, 0),
        "actualChurnRate": round(churned / scored, 6) if scored else 0.0,
        "scoredCustomers": scored,
        "riskCounts": {
            level: sum(1 for row in rows if row.get("riskLevel") == level)
            for level in _RISK_LEVELS
        },
        "churnBasis": "actual" if use_actual else "prediction",
    }

    confusion = {"TP": 0, "FP": 0, "TN": 0, "FN": 0}
    for row in labeled:
        actual_yes = str(row.get("actual", "")).strip().casefold() == "yes"
        predicted_yes = str(row.get("prediction", "")).strip().upper() == "CHURN"
        if actual_yes and predicted_yes:
            confusion["TP"] += 1
        elif not actual_yes and predicted_yes:
            confusion["FP"] += 1
        elif not actual_yes:
            confusion["TN"] += 1
        else:
            confusion["FN"] += 1
    evaluated = len(labeled)
    if evaluated:
        accuracy = (confusion["TP"] + confusion["TN"]) / evaluated
        precision = confusion["TP"] / (confusion["TP"] + confusion["FP"]) if confusion["TP"] + confusion["FP"] else 0.0
        recall = confusion["TP"] / (confusion["TP"] + confusion["FN"]) if confusion["TP"] + confusion["FN"] else 0.0
        f1 = 2 * precision * recall / (precision + recall) if precision + recall else 0.0
        evaluation = {
            "status": "SUCCESS",
            "runId": run_id,
            "modelVersion": model_version,
            "evaluatedRows": evaluated,
            "unlabeledRows": scored - evaluated,
            "confusionMatrix": confusion,
            "metrics": {key: round(value, 6) for key, value in {
                "accuracy": accuracy,
                "precision": precision,
                "recall": recall,
                "f1": f1,
            }.items()},
        }
    else:
        evaluation = {
            "status": "N/A",
            "runId": run_id,
            "modelVersion": model_version,
            "evaluatedRows": 0,
            "unlabeledRows": scored,
            "confusionMatrix": confusion,
            "metrics": {},
        }

    service_statistics: dict[str, list[dict[str, Any]]] = {}
    for dimension in ("Contract", "InternetService", "PaymentMethod"):
        categories: dict[str, list[dict[str, Any]]] = {}
        for row in rows:
            category = str(_upload_feature(row, dimension) or "Unknown")
            bucket = categories.setdefault(category, [{"total": 0, "churn": 0}])[0]
            bucket["total"] += 1
            if (
                str(row.get("actual", "")).strip().casefold() == "yes"
                if use_actual
                else str(row.get("prediction", "")).strip().upper() == "CHURN"
            ):
                bucket["churn"] += 1
        service_statistics[dimension] = [
            {
                "category": category,
                "total": values[0]["total"],
                "churn": values[0]["churn"],
                "churnRate": round(values[0]["churn"] / values[0]["total"], 6),
            }
            for category, values in sorted(categories.items())
        ]

    tenure_buckets = ("0-12", "13-24", "25-48", "49+")
    segment_statistics: dict[str, list[dict[str, Any]]] = {}
    for dimension in ("tenure", "riskLevel"):
        buckets: dict[str, dict[str, int]] = {}
        for row in rows:
            if dimension == "riskLevel":
                segment = str(row.get("riskLevel") or "Unknown")
            else:
                try:
                    tenure = int(float(_upload_feature(row, "tenure")))
                    segment = "0-12" if tenure <= 12 else "13-24" if tenure <= 24 else "25-48" if tenure <= 48 else "49+"
                except (TypeError, ValueError):
                    segment = "Unknown"
            bucket = buckets.setdefault(segment, {"total": 0, "churn": 0})
            bucket["total"] += 1
            if (
                str(row.get("actual", "")).strip().casefold() == "yes"
                if use_actual
                else str(row.get("prediction", "")).strip().upper() == "CHURN"
            ):
                bucket["churn"] += 1
        ordered = [item for item in tenure_buckets if item in buckets] if dimension == "tenure" else sorted(buckets)
        segment_statistics[dimension] = [
            {
                "segment": segment,
                "total": buckets[segment]["total"],
                "churn": buckets[segment]["churn"],
                "churnRate": round(buckets[segment]["churn"] / buckets[segment]["total"], 6),
            }
            for segment in ordered
        ]

    report = {
        "status": str(job.get("status", "SUCCESS")),
        "runId": run_id,
        "modelVersion": model_version,
        "jobs": {"UPLOAD": "SUCCESS"},
        "evaluation": evaluation,
        "serviceStatistics": {
            "status": "SUCCESS",
            "runId": run_id,
            "modelVersion": model_version,
            "dimensions": list(service_statistics),
            "statistics": service_statistics,
        },
        "segmentStatistics": {
            "status": "SUCCESS",
            "runId": run_id,
            "modelVersion": model_version,
            "dimensions": list(segment_statistics),
            "statistics": segment_statistics,
        },
    }
    return {
        "runId": run_id,
        "modelVersion": model_version,
        "status": report["status"],
        "overview": overview,
        "evaluation": evaluation,
        "report": report,
    }


def _upload_search_row(upload_id: str, row: dict[str, Any]) -> dict[str, Any]:
    result = {
        "runId": upload_id,
        "customerID": row.get("customerID", ""),
        "Churn": row.get("actual", ""),
        "prediction": row.get("prediction", ""),
        "riskLevel": row.get("riskLevel", ""),
        "probability": row.get("probability", ""),
        "Contract": _upload_feature(row, "Contract"),
        "InternetService": _upload_feature(row, "InternetService"),
        "PaymentMethod": _upload_feature(row, "PaymentMethod"),
        "tenure": _upload_feature(row, "tenure"),
        "modelVersion": row.get("modelVersion", ""),
    }
    return result


class PyMongoRepository:
    """Repository backed by MongoDB collections used by the serving layer."""

    def __init__(self, uri: str = "mongodb://localhost:27017", database: str = "customer_churn") -> None:
        try:
            from pymongo import ASCENDING, MongoClient
        except ImportError as error:
            raise RuntimeError("Chua cai pymongo. Hay chay: pip install pymongo") from error
        self._client = MongoClient(uri, serverSelectionTimeoutMS=5000)
        self._client.admin.command("ping")
        self._database = self._client[database]
        self._cleaned_customers = self._database["cleaned_customers"]
        self._customers = self._database["prediction_details"]
        self._reports = self._database["evaluation_reports"]
        self._web_predictions = self._database["web_predictions"]
        self._upload_jobs = self._database["upload_jobs"]
        self._cleaned_customers.create_index([ ("runId", ASCENDING), ("customerID", ASCENDING) ], unique=True)
        self._cleaned_customers.create_index("customerID")
        self._cleaned_customers.create_index("Churn")
        self._customers.create_index([ ("runId", ASCENDING), ("customerID", ASCENDING) ], unique=True)
        self._customers.create_index([ ("runId", ASCENDING), ("riskLevel", ASCENDING) ])
        self._customers.create_index([ ("runId", ASCENDING), ("prediction", ASCENDING) ])
        self._reports.create_index("runId", unique=True)
        for field in ("customerID", "createdAt", "uploadId", "prediction", "riskLevel"):
            self._web_predictions.create_index(field)
        for field in ("createdAt", "status"):
            self._upload_jobs.create_index(field)

    def upsert_customer(self, row: dict[str, Any]) -> None:
        document = customer_document(row)
        self._customers.replace_one({"_id": document["_id"]}, document, upsert=True)

    def upsert_clean_customer(self, row: dict[str, Any]) -> None:
        document = clean_customer_document(row)
        self._cleaned_customers.replace_one({"_id": document["_id"]}, document, upsert=True)

    def upsert_report(self, report: dict[str, Any]) -> None:
        document = report_document(report)
        self._reports.replace_one({"_id": document["_id"]}, document, upsert=True)

    def save_web_prediction(self, row: dict[str, Any]) -> None:
        document = web_prediction_document(row)
        self._web_predictions.replace_one({"_id": document["_id"]}, document, upsert=True)

    def save_web_predictions(self, rows: list[dict[str, Any]]) -> None:
        from pymongo import ReplaceOne

        operations = []
        for row in rows:
            document = web_prediction_document(row)
            operations.append(
                ReplaceOne({"_id": document["_id"]}, document, upsert=True)
            )
        if operations:
            self._web_predictions.bulk_write(operations, ordered=False)

    def get_web_prediction(self, request_id: str) -> dict[str, Any] | None:
        return self._web_predictions.find_one({"_id": str(request_id)}, {"_id": 0})

    def delete_web_predictions_by_upload(self, upload_id: str) -> None:
        self._web_predictions.delete_many({"uploadId": str(upload_id)})

    def save_upload_job(self, row: dict[str, Any]) -> None:
        document = upload_job_document(row)
        self._upload_jobs.replace_one({"_id": document["_id"]}, document, upsert=True)

    def get_upload_job(self, upload_id: str) -> dict[str, Any] | None:
        return self._upload_jobs.find_one({"_id": str(upload_id)}, {"_id": 0})

    def list_runs(self) -> list[dict[str, Any]]:
        reports = list(self._reports.find({}, {"_id": 0}).sort("runId", -1))
        uploads = [
            {
                "runId": row["uploadId"],
                "modelVersion": row.get("modelVersion", ""),
                "status": row.get("status", ""),
                "source": "UPLOAD",
                "originalFilename": row.get("originalFilename", ""),
                "createdAt": row.get("createdAt"),
            }
            for row in self._upload_jobs.find(
                {"status": {"$in": ["SUCCESS", "PARTIAL_SUCCESS"]}},
                {"_id": 0},
            ).sort("createdAt", -1)
        ]
        return uploads + reports

    def get_summary(self, run_id: str) -> dict[str, Any] | None:
        report = self._reports.find_one({"runId": run_id}, {"_id": 0})
        if report is not None:
            return report
        job = self.get_upload_job(run_id)
        if job is None:
            return None
        rows = list(self._web_predictions.find({"uploadId": run_id}, {"_id": 0}))
        return _upload_dashboard(job, rows)["report"]

    def get_overview(self, run_id: str) -> dict[str, Any]:
        job = self.get_upload_job(run_id)
        if job is not None:
            rows = list(self._web_predictions.find({"uploadId": run_id}, {"_id": 0}))
            return _upload_dashboard(job, rows)["overview"]
        total = self._cleaned_customers.count_documents({"runId": run_id})
        churned = self._cleaned_customers.count_documents({"runId": run_id, "Churn": "Yes"})
        risk_counts = {
            level: self._customers.count_documents({"runId": run_id, "riskLevel": level})
            for level in _RISK_LEVELS
        }
        return {
            "runId": run_id,
            "totalCustomers": total,
            "actualChurned": churned,
            "actualStayed": total - churned,
            "actualChurnRate": round(churned / total, 6) if total else 0.0,
            "scoredCustomers": sum(risk_counts.values()),
            "riskCounts": risk_counts,
        }

    def get_dashboard(self, run_id: str) -> dict[str, Any]:
        job = self.get_upload_job(run_id)
        if job is not None:
            rows = list(self._web_predictions.find({"uploadId": run_id}, {"_id": 0}))
            return _upload_dashboard(job, rows)
        report = self.get_summary(run_id)
        public_report = _public_document(report) if report is not None else None
        return {
            "runId": run_id,
            "overview": self.get_overview(run_id),
            "evaluation": deepcopy(public_report.get("evaluation", {})) if public_report else {},
            "report": public_report,
        }

    def search_customers(self, run_id: str, filters: dict[str, str]) -> list[dict[str, Any]]:
        query: dict[str, Any] = {"runId": run_id}
        customer_query = str(filters.get("q", "")).strip()
        if customer_query:
            query["customerID"] = {"$regex": re.escape(customer_query), "$options": "i"}
        for field in _FILTER_FIELDS:
            value = str(filters.get(field, "")).strip()
            if value:
                query[field] = value
        return list(self._customers.find(query, {"_id": 0}).sort("customerID", 1).limit(1000))

    def search_serving_customers(self, run_id: str, filters: dict[str, str]) -> list[dict[str, Any]]:
        if self.get_upload_job(run_id) is not None:
            rows = [
                _upload_search_row(run_id, row)
                for row in self._web_predictions.find({"uploadId": run_id}, {"_id": 0})
            ]
            rows = _apply_filters(rows, filters)
            rows.sort(key=lambda row: str(row.get("customerID", "")))
            return rows[:1000]
        clean_rows = list(self._cleaned_customers.find({"runId": run_id}, {"_id": 0}))
        prediction_rows = list(self._customers.find({"runId": run_id}, {"_id": 0}))
        predictions = {str(row.get("customerID")): row for row in prediction_rows}
        rows: list[dict[str, Any]] = []
        for source in clean_rows:
            row = deepcopy(source)
            row.update({field: "" for field in _PREDICTION_FIELDS})
            prediction = predictions.get(str(row.get("customerID")))
            if prediction:
                row.update(prediction)
            rows.append(row)
        rows = _apply_filters(rows, filters)
        rows.sort(key=lambda row: str(row.get("customerID", "")))
        return rows[:1000]
