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

    def process(self, csv_source: Path | str | TextIO | io.BytesIO, *, original_filename: str) -> dict[str, Any]:
        upload_id = str(uuid4())
        rows = self._read_rows(csv_source)
        if len(rows) > self.max_rows:
            raise UploadTooManyRowsError(f"CSV vuot qua gioi han {self.max_rows} dong")

        rejected: list[dict[str, Any]] = []
        successes = 0
        reasons: Counter[str] = Counter()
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
            prediction = dict(prediction)
            prediction["uploadId"] = upload_id
            self.repository.save_web_prediction(prediction)
            successes += 1

        rejected_path = self._write_rejected(upload_id, rejected)
        total = len(rows)
        status = "SUCCESS" if not rejected else "PARTIAL_SUCCESS" if successes else "FAILED"
        now = utc_now_iso()
        model_version = str(getattr(self.prediction_service, "metadata", {}).get("modelVersion", ""))
        job = {
            "uploadId": upload_id,
            "originalFilename": original_filename,
            "modelVersion": model_version,
            "status": status,
            "totalRows": total,
            "successRows": successes,
            "rejectedRows": len(rejected),
            "rejectionReasons": dict(reasons),
            "createdAt": now,
            "completedAt": now,
        }
        self.repository.save_upload_job(job)
        return {**job, "rejectedPath": str(rejected_path)}

    def _read_rows(self, source: Path | str | TextIO | BinaryIO) -> list[dict[str, str]]:
        close = False
        if isinstance(source, (str, Path)):
            handle = Path(source).open("r", encoding="utf-8-sig", newline="")
            close = True
        elif isinstance(source, io.TextIOBase):
            handle = source
        else:
            content = source.read()
            if isinstance(content, bytes):
                content = content.decode("utf-8-sig")
            handle = io.StringIO(str(content), newline="")
            close = True
        try:
            reader = csv.DictReader(handle)
            headers = [str(value or "").strip() for value in (reader.fieldnames or [])]
            missing = [column for column in BATCH_REQUIRED_COLUMNS if column not in headers]
            if missing:
                raise ValueError(f"CSV thieu cot bat buoc: {', '.join(missing)}")
            return [{str(key): (value if value is not None else "") for key, value in row.items() if key is not None} for row in reader]
        finally:
            if close:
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
