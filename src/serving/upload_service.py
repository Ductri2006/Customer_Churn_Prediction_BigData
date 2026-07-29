from __future__ import annotations

import csv
import io
import json
import os
import tempfile
from collections import Counter
from pathlib import Path
from typing import Any, BinaryIO, TextIO
from uuid import uuid4

from src.common.constants import BATCH_REQUIRED_COLUMNS
from src.common.time_utils import utc_now_iso
from src.serving.mongo_repository import Repository
from src.serving.prediction_service import PredictionValidationError

_CSV_FORMULA_PREFIXES = ("=", "+", "-", "@")


class UploadTooManyRowsError(ValueError):
    """Raised before prediction when a CSV exceeds the configured row limit."""


class UploadInvalidCsvError(ValueError):
    """Raised for malformed, undecodable, or schema-invalid CSV input."""


class UploadProcessingError(RuntimeError):
    """Carries a queryable upload id when processing fails after job creation."""

    def __init__(
        self,
        upload_id: str,
        message: str,
        *,
        cleanup_required: bool = False,
        cleanup_error: str = "",
    ) -> None:
        self.upload_id = upload_id
        self.cleanup_required = cleanup_required
        self.cleanup_error = cleanup_error
        super().__init__(message)


class UploadService:
    def __init__(
        self,
        prediction_service: Any,
        repository: Repository,
        artifact_root: Path | str,
        max_rows: int = 10000,
    ) -> None:
        self.prediction_service = prediction_service
        self.repository = repository
        self.artifact_root = Path(artifact_root)
        self.max_rows = max(1, int(max_rows))

    def process(
        self,
        csv_source: Path | str | TextIO | BinaryIO,
        *,
        original_filename: str,
    ) -> dict[str, Any]:
        upload_id = str(uuid4())
        rows = self._read_rows(csv_source)
        created_at = utc_now_iso()
        model_version = str(
            getattr(self.prediction_service, "metadata", {}).get("modelVersion", "")
        )
        initial_job = {
            "uploadId": upload_id,
            "originalFilename": original_filename,
            "modelVersion": model_version,
            "status": "PROCESSING",
            "totalRows": len(rows),
            "successRows": 0,
            "rejectedRows": 0,
            "rejectionReasons": {},
            "createdAt": created_at,
            "completedAt": None,
        }
        self.repository.save_upload_job(initial_job)

        rejected: list[dict[str, Any]] = []
        predictions: list[dict[str, Any]] = []
        reasons: Counter[str] = Counter()
        batch_predict = getattr(self.prediction_service, "predict_batch", None)
        if callable(batch_predict):
            try:
                batch_results = batch_predict(rows, source="UPLOAD")
            except Exception as error:
                failed_job = {
                    **initial_job,
                    "status": "FAILED",
                    "error": str(error) or error.__class__.__name__,
                    "completedAt": utc_now_iso(),
                }
                self.repository.save_upload_job(failed_job)
                raise UploadProcessingError(
                    upload_id,
                    str(error) or error.__class__.__name__,
                ) from error
            for row_number, row, result in zip(range(2, len(rows) + 2), rows, batch_results):
                if isinstance(result, PredictionValidationError):
                    reason = self._error_reason(result)
                    reasons[reason] += 1
                    rejected.append(
                        {
                            "rowNumber": row_number,
                            "customerID": str(row.get("customerID", "")),
                            "errorReason": reason,
                            "rawRecord": json.dumps(dict(row), ensure_ascii=False, sort_keys=True),
                        }
                    )
                    continue
                prediction = dict(result)
                prediction["uploadId"] = upload_id
                prediction["actual"] = str(row.get("Churn", "") or "").strip()
                for field in ("Contract", "InternetService", "PaymentMethod", "tenure"):
                    prediction[field] = row.get(field, "")
                predictions.append(prediction)
        else:
            for row_number, row in enumerate(rows, start=2):
                try:
                    prediction = self.prediction_service.predict(row, source="UPLOAD")
                except PredictionValidationError as error:
                    reason = self._error_reason(error)
                    reasons[reason] += 1
                    rejected.append(
                        {
                            "rowNumber": row_number,
                            "customerID": str(row.get("customerID", "")),
                            "errorReason": reason,
                            "rawRecord": json.dumps(dict(row), ensure_ascii=False, sort_keys=True),
                        }
                    )
                    continue
                except Exception as error:
                    failed_job = {
                        **initial_job,
                        "status": "FAILED",
                        "successRows": len(predictions),
                        "rejectedRows": len(rejected),
                        "rejectionReasons": dict(reasons),
                        "error": str(error) or error.__class__.__name__,
                        "completedAt": utc_now_iso(),
                    }
                    try:
                        self.repository.save_upload_job(failed_job)
                    except Exception as failed_job_error:
                        raise UploadProcessingError(
                            upload_id,
                            str(failed_job_error) or failed_job_error.__class__.__name__,
                        ) from failed_job_error
                    raise UploadProcessingError(
                        upload_id,
                        str(error) or error.__class__.__name__,
                    ) from error
                prediction = dict(prediction)
                prediction["uploadId"] = upload_id
                prediction["actual"] = str(row.get("Churn", "") or "").strip()
                for field in ("Contract", "InternetService", "PaymentMethod", "tenure"):
                    prediction[field] = row.get(field, "")
                predictions.append(prediction)

        total = len(rows)
        successes = len(predictions)
        status = "SUCCESS" if not rejected else "PARTIAL_SUCCESS" if successes else "FAILED"
        job_base = {
            "uploadId": upload_id,
            "originalFilename": original_filename,
            "modelVersion": model_version,
            "totalRows": total,
            "successRows": successes,
            "rejectedRows": len(rejected),
            "rejectionReasons": dict(reasons),
            "createdAt": created_at,
        }
        try:
            rejected_path = self._write_rejected(upload_id, rejected)
            save_many = getattr(self.repository, "save_web_predictions", None)
            if callable(save_many):
                save_many(predictions)
            else:
                for prediction in predictions:
                    self.repository.save_web_prediction(prediction)
            job = {**job_base, "status": status, "completedAt": utc_now_iso()}
            self.repository.save_upload_job(job)
        except Exception as error:
            cleanup_required = False
            cleanup_error = ""
            try:
                self.repository.delete_web_predictions_by_upload(upload_id)
            except Exception as cleanup_failure:
                cleanup_required = True
                cleanup_error = (
                    str(cleanup_failure) or cleanup_failure.__class__.__name__
                )
            failed_job = {
                **job_base,
                "status": "FAILED",
                "error": str(error) or error.__class__.__name__,
                "completedAt": utc_now_iso(),
            }
            if cleanup_required:
                failed_job["cleanupRequired"] = True
                failed_job["cleanupError"] = cleanup_error
            try:
                self.repository.save_upload_job(failed_job)
            except Exception as failed_job_error:
                raise UploadProcessingError(
                    upload_id,
                    str(failed_job_error) or failed_job_error.__class__.__name__,
                    cleanup_required=cleanup_required,
                    cleanup_error=cleanup_error,
                ) from failed_job_error
            raise UploadProcessingError(
                upload_id,
                str(error) or error.__class__.__name__,
                cleanup_required=cleanup_required,
                cleanup_error=cleanup_error,
            ) from error
        return {**job, "rejectedPath": str(rejected_path)}

    def _read_rows(self, source: Path | str | TextIO | BinaryIO) -> list[dict[str, str]]:
        close = False
        handle: TextIO | None = None
        try:
            if isinstance(source, (str, Path)):
                handle = Path(source).open("r", encoding="utf-8-sig", newline="")
                close = True
            elif isinstance(source, io.TextIOBase):
                handle = source
            else:
                handle = io.TextIOWrapper(source, encoding="utf-8-sig", newline="")
                close = True
            reader = csv.DictReader(handle)
            headers = [str(value or "").strip() for value in (reader.fieldnames or [])]
            missing = [column for column in BATCH_REQUIRED_COLUMNS if column not in headers]
            if missing:
                raise UploadInvalidCsvError(f"CSV thieu cot bat buoc: {', '.join(missing)}")
            rows: list[dict[str, str]] = []
            for row_index, row in enumerate(reader, start=1):
                if row_index > self.max_rows:
                    raise UploadTooManyRowsError(
                        f"CSV vuot qua gioi han {self.max_rows} dong"
                    )
                rows.append(
                    {
                        str(key): (value if value is not None else "")
                        for key, value in row.items()
                        if key is not None
                    }
                )
            return rows
        except (UploadInvalidCsvError, UploadTooManyRowsError):
            raise
        except (
            OSError,
            UnicodeError,
            csv.Error,
            TypeError,
            ValueError,
            AttributeError,
        ) as error:
            raise UploadInvalidCsvError(f"CSV khong hop le: {error}") from error
        finally:
            if close and handle is not None:
                handle.close()

    def _write_rejected(self, upload_id: str, rows: list[dict[str, Any]]) -> Path:
        directory = self.artifact_root / "uploads" / upload_id
        directory.mkdir(parents=True, exist_ok=True)
        destination = directory / "rejected.csv"
        fd, temporary = tempfile.mkstemp(prefix="rejected-", suffix=".tmp", dir=directory)
        try:
            with os.fdopen(fd, "w", encoding="utf-8", newline="") as handle:
                writer = csv.DictWriter(
                    handle,
                    fieldnames=["rowNumber", "customerID", "errorReason", "rawRecord"],
                    lineterminator="\n",
                )
                writer.writeheader()
                writer.writerows(
                    {
                        key: ("'" + str(value) if isinstance(value, str) and value.startswith(_CSV_FORMULA_PREFIXES) else value)
                        for key, value in row.items()
                    }
                    for row in rows
                )
                handle.flush()
                os.fsync(handle.fileno())
            os.replace(temporary, destination)
        finally:
            if os.path.exists(temporary):
                os.unlink(temporary)
        return destination

    @staticmethod
    def _error_reason(error: Exception) -> str:
        fields = getattr(error, "fields", None)
        if isinstance(fields, dict) and fields:
            return "; ".join(f"{key}: {value}" for key, value in fields.items())
        return str(error) or error.__class__.__name__
