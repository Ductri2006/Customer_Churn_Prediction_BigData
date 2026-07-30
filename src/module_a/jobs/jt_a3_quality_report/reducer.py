from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from src.common.exceptions import ReconciliationError


def build_quality_report(
    a1_manifest: Mapping[str, Any],
    a2_manifest: Mapping[str, Any],
) -> dict[str, Any]:
    """Kiểm tra các đẳng thức bắt buộc trước khi tạo report cho UI."""

    run_id = str(a1_manifest["runId"])
    if str(a2_manifest["runId"]) != run_id:
        raise ReconciliationError("A1 và A2 không cùng runId")
    input_rows = int(a1_manifest["inputRows"])
    valid_rows = int(a1_manifest["validRows"])
    invalid_rows = int(a1_manifest["invalidRows"])
    a2_valid_rows = int(a2_manifest["validRows"])
    train_rows = int(a2_manifest["trainRows"])
    test_rows = int(a2_manifest["testRows"])
    duplicate_count = int(a2_manifest["duplicateCount"])
    if input_rows != valid_rows + invalid_rows:
        raise ReconciliationError("inputRows != validRows + invalidRows")
    if valid_rows != a2_valid_rows:
        raise ReconciliationError("validRows của A1 và A2 không khớp")
    if a2_valid_rows != train_rows + test_rows:
        raise ReconciliationError("validRows != trainRows + testRows")
    if duplicate_count != 0:
        raise ReconciliationError("A2 vẫn còn duplicate customerID")
    reject_rate = invalid_rows / input_rows if input_rows else 0.0
    return {
        "status": "SUCCESS",
        "runId": run_id,
        "inputRows": input_rows,
        "validRows": valid_rows,
        "invalidRows": invalid_rows,
        "trainRows": train_rows,
        "testRows": test_rows,
        "duplicateCount": duplicate_count,
        "rejectRate": round(reject_rate, 6),
        "errorCounts": dict(
            sorted(dict(a1_manifest.get("errorCounts", {})).items())
        ),
    }
