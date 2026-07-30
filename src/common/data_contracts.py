from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import Any

from src.common.constants import RAW_COLUMNS
from src.common.exceptions import ContractError


class RowValidationError(ValueError):
    """Lỗi của một dòng dữ liệu; job vẫn tiếp tục và đưa dòng sang rejected."""

    def __init__(self, row_number: int, reason: str) -> None:
        self.row_number = row_number
        self.reason = reason
        super().__init__(f"Dòng {row_number}: {reason}")


CATEGORY_VALUES: dict[str, tuple[str, ...]] = {
    "gender": ("Female", "Male"),
    "Partner": ("Yes", "No"),
    "Dependents": ("Yes", "No"),
    "PhoneService": ("Yes", "No"),
    "MultipleLines": ("Yes", "No", "No phone service"),
    "InternetService": ("DSL", "Fiber optic", "No"),
    "OnlineSecurity": ("Yes", "No", "No internet service"),
    "OnlineBackup": ("Yes", "No", "No internet service"),
    "DeviceProtection": ("Yes", "No", "No internet service"),
    "TechSupport": ("Yes", "No", "No internet service"),
    "StreamingTV": ("Yes", "No", "No internet service"),
    "StreamingMovies": ("Yes", "No", "No internet service"),
    "Contract": ("Month-to-month", "One year", "Two year"),
    "PaperlessBilling": ("Yes", "No"),
    "PaymentMethod": (
        "Electronic check",
        "Mailed check",
        "Bank transfer (automatic)",
        "Credit card (automatic)",
    ),
    "Churn": ("Yes", "No"),
}


def require_raw_columns(actual_columns: Sequence[str]) -> None:
    """Kiểm tra CSV có đúng 21 cột của dữ liệu Telco trước khi chạy mapper."""

    actual = list(actual_columns)
    missing = [column for column in RAW_COLUMNS if column not in actual]
    unexpected = [column for column in actual if column not in RAW_COLUMNS]
    duplicated = sorted({column for column in actual if actual.count(column) > 1})
    if missing or unexpected or duplicated or len(actual) != len(RAW_COLUMNS):
        details: list[str] = []
        if missing:
            details.append(f"thiếu cột {missing}")
        if unexpected:
            details.append(f"cột không hỗ trợ {unexpected}")
        if duplicated:
            details.append(f"cột bị lặp {duplicated}")
        if not details:
            details.append(f"cần đúng {len(RAW_COLUMNS)} cột")
        raise ContractError("Raw CSV sai schema: " + "; ".join(details))


def _text(row: Mapping[str, Any], column: str, row_number: int) -> str:
    value = row.get(column)
    if value is None:
        raise RowValidationError(row_number, f"{column} bị thiếu")
    return str(value).strip()


def _integer(
    row: Mapping[str, Any],
    column: str,
    row_number: int,
    *,
    allowed: set[int] | None = None,
) -> int:
    raw = _text(row, column, row_number)
    try:
        value = int(raw)
    except ValueError as exc:
        raise RowValidationError(
            row_number, f"{column} phải là số nguyên, nhận {raw!r}"
        ) from exc
    if value < 0:
        raise RowValidationError(row_number, f"{column} không được âm")
    if allowed is not None and value not in allowed:
        raise RowValidationError(
            row_number, f"{column} chỉ nhận {sorted(allowed)}, nhận {value}"
        )
    return value


def _decimal(
    row: Mapping[str, Any],
    column: str,
    row_number: int,
    *,
    allow_blank: bool = False,
) -> float | str:
    raw = _text(row, column, row_number)
    if allow_blank and raw == "":
        # Dataset gốc có khách hàng tenure=0 chưa phát sinh TotalCharges. Giữ rỗng
        # để SimpleImputer của Module B xử lý, thay vì loại bỏ record hợp lệ này.
        return ""
    try:
        value = float(raw)
    except ValueError as exc:
        raise RowValidationError(
            row_number, f"{column} phải là số, nhận {raw!r}"
        ) from exc
    if value < 0:
        raise RowValidationError(row_number, f"{column} không được âm")
    return value


def _category(row: Mapping[str, Any], column: str, row_number: int) -> str:
    raw = _text(row, column, row_number)
    canonical_by_case = {
        allowed.casefold(): allowed for allowed in CATEGORY_VALUES[column]
    }
    canonical = canonical_by_case.get(raw.casefold())
    if canonical is None:
        raise RowValidationError(
            row_number,
            f"{column} có giá trị không hợp lệ {raw!r}; "
            f"chỉ nhận {list(CATEGORY_VALUES[column])}",
        )
    return canonical


def normalize_raw_row(
    row: Mapping[str, Any],
    *,
    row_number: int,
) -> dict[str, Any]:
    """Chuẩn hóa một record Telco và trả dữ liệu sạch theo đúng thứ tự 21 cột."""

    customer_id = _text(row, "customerID", row_number)
    if not customer_id:
        raise RowValidationError(row_number, "customerID không được rỗng")

    normalized: dict[str, Any] = {}
    normalized["customerID"] = customer_id
    normalized["gender"] = _category(row, "gender", row_number)
    normalized["SeniorCitizen"] = _integer(
        row, "SeniorCitizen", row_number, allowed={0, 1}
    )
    for column in ("Partner", "Dependents"):
        normalized[column] = _category(row, column, row_number)
    normalized["tenure"] = _integer(row, "tenure", row_number)
    for column in (
        "PhoneService",
        "MultipleLines",
        "InternetService",
        "OnlineSecurity",
        "OnlineBackup",
        "DeviceProtection",
        "TechSupport",
        "StreamingTV",
        "StreamingMovies",
        "Contract",
        "PaperlessBilling",
        "PaymentMethod",
    ):
        normalized[column] = _category(row, column, row_number)
    normalized["MonthlyCharges"] = _decimal(
        row, "MonthlyCharges", row_number
    )
    normalized["TotalCharges"] = _decimal(
        row, "TotalCharges", row_number, allow_blank=True
    )
    normalized["Churn"] = _category(row, "Churn", row_number)
    return {column: normalized[column] for column in RAW_COLUMNS}
