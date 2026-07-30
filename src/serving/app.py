from __future__ import annotations

import csv
import io
import os
from collections.abc import Mapping
from pathlib import Path
from typing import Any

from flask import Flask, Response, jsonify, render_template, request, send_file
from werkzeug.exceptions import HTTPException, NotFound
from werkzeug.utils import secure_filename

from src.common.constants import PREDICTION_DETAIL_COLUMNS
from src.serving.mongo_repository import PyMongoRepository, Repository
from src.serving.prediction_service import PredictionService, PredictionValidationError
from src.serving.upload_service import (
    UploadInvalidCsvError,
    UploadProcessingError,
    UploadService,
    UploadTooManyRowsError,
)


_CSV_FORMULA_PREFIXES = ("=", "+", "-", "@")


def _sanitize_csv_cell(value: Any) -> Any:
    """Neutralize spreadsheet formulas while preserving non-string values."""

    if isinstance(value, str) and value.startswith(_CSV_FORMULA_PREFIXES):
        return "'" + value
    return value


def _sanitize_csv_row(row: Mapping[str, Any]) -> dict[str, Any]:
    return {key: _sanitize_csv_cell(value) for key, value in row.items()}


def _csv_attachment_name(run_id: str, suffix: str, fallback: str) -> str:
    safe_run_id = secure_filename(str(run_id))
    return f"{safe_run_id}-{suffix}.csv" if safe_run_id else fallback


def _legacy_filters() -> dict[str, str]:
    return {
        key: request.args.get(key, "")
        for key in (
            "q",
            "prediction",
            "riskLevel",
            "Contract",
            "InternetService",
            "PaymentMethod",
        )
    }


def _analytics_filters() -> dict[str, str]:
    return {**_legacy_filters(), "Churn": request.args.get("Churn", "")}


def api_error(code: str, message: str, status: int, fields=None):
    """Tra loi API thong nhat de frontend co the xu ly theo mot hop dong."""

    payload = {"error": {"code": code, "message": message}}
    if fields:
        payload["error"]["fields"] = fields
    return jsonify(payload), status


def create_app(
    repository: Repository | None = None,
    prediction_service: PredictionService | None = None,
    config: Mapping[str, Any] | None = None,
) -> Flask:
    """Tao Flask app va co gang khoi tao phu thuoc tuy chon mot cach an toan."""

    app = Flask(__name__)
    app.config.from_mapping(
        UPLOAD_MAX_MB=int(os.environ.get("UPLOAD_MAX_MB", "10")),
        UPLOAD_MAX_ROWS=int(os.environ.get("UPLOAD_MAX_ROWS", "10000")),
        WEB_ARTIFACT_ROOT=os.environ.get("WEB_ARTIFACT_ROOT", "artifacts/web"),
        MODEL_PATH=os.environ.get("MODEL_PATH", ""),
    )
    if config:
        app.config.update(config)
    try:
        upload_max_mb = int(app.config.get("UPLOAD_MAX_MB", 10))
    except (TypeError, ValueError):
        upload_max_mb = 10
    app.config["MAX_CONTENT_LENGTH"] = max(upload_max_mb, 1) * 1024 * 1024

    initialization_errors: list[str] = []
    active_repository = repository
    if active_repository is None:
        try:
            active_repository = PyMongoRepository(
                uri=os.environ.get("MONGO_URI", "mongodb://localhost:27017"),
                database=os.environ.get("MONGO_DATABASE", "customer_churn"),
            )
        except Exception as error:  # Mongo is optional while rendering the shell.
            initialization_errors.append(f"repository: {error}")
            app.logger.warning("Khong khoi tao duoc MongoDB repository: %s", error)

    active_prediction_service = prediction_service
    model_path = str(app.config.get("MODEL_PATH", "")).strip()
    if active_prediction_service is None and model_path:
        try:
            active_prediction_service = PredictionService.from_artifact(Path(model_path))
        except Exception as error:  # A missing model must not stop HTML pages.
            initialization_errors.append(f"prediction_service: {error}")
            app.logger.warning("Khong khoi tao duoc prediction service: %s", error)

    app.extensions["repository"] = active_repository
    app.extensions["prediction_service"] = active_prediction_service
    app.extensions["upload_service"] = (
        UploadService(
            prediction_service=active_prediction_service,
            repository=active_repository,
            artifact_root=Path(str(app.config["WEB_ARTIFACT_ROOT"])),
            max_rows=app.config["UPLOAD_MAX_ROWS"],
        )
        if active_prediction_service is not None and active_repository is not None
        else None
    )
    app.extensions["initialization_errors"] = initialization_errors

    @app.errorhandler(404)
    def handle_not_found(error: NotFound):
        if request.path.startswith("/api/"):
            return api_error("NOT_FOUND", "Khong tim thay tai nguyen API", 404)
        return error

    @app.errorhandler(Exception)
    def handle_exception(error: Exception):
        if request.path.startswith("/api/"):
            if isinstance(error, HTTPException):
                return api_error(
                    "HTTP_ERROR", error.description or "Yeu cau khong hop le", error.code or 500
                )
            app.logger.exception("Loi API khong xu ly duoc")
            return api_error("INTERNAL_ERROR", "Loi noi bo may chu", 500)
        raise error

    @app.get("/")
    def home() -> str:
        return render_template("home.html")

    @app.get("/dashboard", endpoint="dashboard_page")
    def dashboard_page() -> str:
        return render_template("dashboard.html")

    @app.get("/prediction", endpoint="prediction_page")
    def prediction_page() -> str:
        return render_template("prediction.html")

    @app.get("/search", endpoint="search_page")
    def search_page() -> str:
        return render_template("search.html")

    @app.get("/upload", endpoint="upload_page")
    def upload_page() -> str:
        return render_template("upload.html")

    @app.post("/api/predict")
    def predict() -> Response | tuple[Response, int]:
        payload = request.get_json(silent=True)
        if not request.is_json or not isinstance(payload, dict):
            return api_error(
                "VALIDATION_ERROR",
                "Body phai la mot JSON object",
                400,
            )
        if active_prediction_service is None:
            return api_error(
                "MODEL_UNAVAILABLE",
                "Prediction service chua san sang",
                503,
            )
        if active_repository is None:
            return api_error(
                "SERVICE_UNAVAILABLE",
                "Repository chua san sang",
                503,
            )
        try:
            prediction = active_prediction_service.predict(payload, source="FORM")
        except PredictionValidationError as error:
            return api_error(
                "VALIDATION_ERROR",
                str(error),
                400,
                fields=error.fields,
            )
        active_repository.save_web_prediction(prediction)
        saved = active_repository.get_web_prediction(str(prediction["requestId"]))
        return jsonify(prediction if saved is None else saved), 201

    def public_upload_job(job: dict[str, Any]) -> dict[str, Any]:
        result = {key: value for key, value in job.items() if key != "rejectedPath"}
        if result.get("uploadId"):
            result["runId"] = result["uploadId"]
            result["source"] = "UPLOAD"
        if result.get("rejectedRows", 0):
            result["rejectedUrl"] = f"/api/uploads/{result['uploadId']}/rejected.csv"
        return result

    @app.post("/api/upload")
    def upload() -> Response | tuple[Response, int]:
        if active_prediction_service is None or active_repository is None:
            return api_error("SERVICE_UNAVAILABLE", "Dich vu du doan chua san sang", 503)
        upload_file = request.files.get("file")
        if upload_file is None or not upload_file.filename:
            return api_error("INVALID_FILE", "Can chon mot tep CSV", 400)
        filename = secure_filename(upload_file.filename)
        if not filename or not filename.casefold().endswith(".csv"):
            return api_error("INVALID_FILE", "Chi chap nhan tep .csv", 400)
        try:
            result = app.extensions["upload_service"].process(
                upload_file.stream, original_filename=filename
            )
        except UploadTooManyRowsError as error:
            return api_error("MAX_ROWS_EXCEEDED", str(error), 400)
        except UploadInvalidCsvError as error:
            return api_error("INVALID_CSV", str(error), 400)
        except UploadProcessingError as error:
            return api_error(
                "INTERNAL_ERROR",
                "Loi noi bo may chu",
                500,
                fields={
                    "uploadId": error.upload_id,
                    "cleanupRequired": error.cleanup_required,
                },
            )
        return jsonify(public_upload_job(result)), 201

    @app.get("/api/uploads/<upload_id>")
    def upload_status(upload_id: str) -> Response | tuple[Response, int]:
        if active_repository is None:
            return api_error("SERVICE_UNAVAILABLE", "Repository chua san sang", 503)
        job = active_repository.get_upload_job(upload_id)
        if job is None:
            return api_error("NOT_FOUND", "Khong tim thay uploadId", 404)
        return jsonify(public_upload_job(job))

    @app.get("/api/uploads/<upload_id>/rejected.csv")
    def upload_rejected(upload_id: str) -> Response | tuple[Response, int]:
        if active_repository is None:
            return api_error("SERVICE_UNAVAILABLE", "Repository chua san sang", 503)
        if active_repository.get_upload_job(upload_id) is None:
            return api_error("NOT_FOUND", "Khong tim thay uploadId", 404)
        safe_id = secure_filename(upload_id)
        if safe_id != upload_id or not safe_id:
            return api_error("NOT_FOUND", "Khong tim thay uploadId", 404)
        path = Path(str(app.config["WEB_ARTIFACT_ROOT"])) / "uploads" / safe_id / "rejected.csv"
        if not path.is_file():
            return api_error("NOT_FOUND", "Khong tim thay tep rejected.csv", 404)
        return send_file(path, mimetype="text/csv", as_attachment=True, download_name="rejected.csv")

    @app.get("/api/runs")
    def runs() -> Response:
        if active_repository is None:
            return api_error("SERVICE_UNAVAILABLE", "Repository chua san sang", 503)
        return jsonify({"items": active_repository.list_runs()})

    def resolve_analytics_run_id() -> str | tuple[Response, int]:
        """Resolve an optional runId while keeping empty repositories usable."""

        requested = request.args.get("runId", "").strip()
        runs = active_repository.list_runs()
        if requested:
            run_ids = {
                str(item.get("runId", "")).strip()
                for item in runs
                if str(item.get("runId", "")).strip()
            }
            if requested not in run_ids:
                return api_error("RUN_NOT_FOUND", "Khong tim thay runId", 404)
            return requested
        if not runs:
            return ""
        return str(runs[0].get("runId", "")).strip()

    @app.get("/api/overview")
    def overview() -> Response | tuple[Response, int]:
        if active_repository is None:
            return api_error("SERVICE_UNAVAILABLE", "Repository chua san sang", 503)
        run_id = resolve_analytics_run_id()
        if not isinstance(run_id, str):
            return run_id
        return jsonify(active_repository.get_overview(run_id))

    @app.get("/api/dashboard")
    def dashboard() -> Response | tuple[Response, int]:
        if active_repository is None:
            return api_error("SERVICE_UNAVAILABLE", "Repository chua san sang", 503)
        run_id = resolve_analytics_run_id()
        if not isinstance(run_id, str):
            return run_id
        return jsonify(active_repository.get_dashboard(run_id))

    @app.get("/api/search")
    def search() -> Response | tuple[Response, int]:
        if active_repository is None:
            return api_error("SERVICE_UNAVAILABLE", "Repository chua san sang", 503)
        run_id = resolve_analytics_run_id()
        if not isinstance(run_id, str):
            return run_id
        items = active_repository.search_serving_customers(run_id, _analytics_filters())
        return jsonify({"runId": run_id, "count": len(items), "items": items})

    @app.get("/api/search.csv")
    def search_csv() -> Response | tuple[Response, int]:
        """Export the same combined serving rows and filters shown by search."""

        if active_repository is None:
            return api_error("SERVICE_UNAVAILABLE", "Repository chua san sang", 503)
        run_id = resolve_analytics_run_id()
        if not isinstance(run_id, str):
            return run_id
        items = active_repository.search_serving_customers(run_id, _analytics_filters())
        fieldnames = [
            "runId",
            "customerID",
            "Churn",
            "prediction",
            "riskLevel",
            "Contract",
            "InternetService",
            "PaymentMethod",
            "probability",
            "actual",
            "tenure",
        ]
        output = io.StringIO()
        writer = csv.DictWriter(
            output,
            fieldnames=fieldnames,
            extrasaction="ignore",
            lineterminator="\n",
        )
        writer.writeheader()
        writer.writerows(_sanitize_csv_row(item) for item in items)
        return Response(
            output.getvalue(),
            content_type="text/csv; charset=utf-8",
            headers={
                "Content-Disposition": f'attachment; filename="{_csv_attachment_name(run_id, "search-results", "search-results.csv")}"'
            },
        )

    @app.get("/api/runs/<run_id>/summary")
    def summary(run_id: str) -> Response | tuple[Response, int]:
        if active_repository is None:
            return api_error("SERVICE_UNAVAILABLE", "Repository chua san sang", 503)
        value = active_repository.get_summary(run_id)
        if value is None:
            return api_error("NOT_FOUND", "Khong tim thay runId", 404)
        return jsonify(value)

    @app.get("/api/runs/<run_id>/customers")
    def customers(run_id: str) -> Response:
        if active_repository is None:
            return api_error("SERVICE_UNAVAILABLE", "Repository chua san sang", 503)
        items = active_repository.search_customers(run_id, _legacy_filters())
        return jsonify({"runId": run_id, "count": len(items), "items": items})

    @app.get("/api/runs/<run_id>/customers.csv")
    def customers_csv(run_id: str) -> Response:
        if active_repository is None:
            return api_error("SERVICE_UNAVAILABLE", "Repository chua san sang", 503)
        items = active_repository.search_customers(run_id, _legacy_filters())
        fieldnames = [
            column
            for column in PREDICTION_DETAIL_COLUMNS
            if column != "featureSnapshot"
        ]
        output = io.StringIO()
        writer = csv.DictWriter(
            output,
            fieldnames=fieldnames,
            extrasaction="ignore",
            lineterminator="\n",
        )
        writer.writeheader()
        writer.writerows(_sanitize_csv_row(item) for item in items)
        return Response(
            output.getvalue(),
            content_type="text/csv; charset=utf-8",
            headers={
                "Content-Disposition": f'attachment; filename="{_csv_attachment_name(run_id, "customers", "customers.csv")}"'
            },
        )

    return app


def main() -> None:
    app = create_app()
    app.run(host="127.0.0.1", port=int(os.environ.get("PORT", "5000")), debug=False)


if __name__ == "__main__":
    main()
