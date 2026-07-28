from __future__ import annotations

import unittest

from src.common.constants import RAW_COLUMNS
from src.common.data_contracts import (
    RowValidationError,
    normalize_raw_row,
    require_raw_columns,
)
from src.common.exceptions import ContractError


def valid_raw_row() -> dict[str, str]:
    """Tạo một dòng Telco hợp lệ để từng test chỉ sửa trường đang quan tâm."""

    return {
        "customerID": "7590-VHVEG",
        "gender": "Female",
        "SeniorCitizen": "0",
        "Partner": "Yes",
        "Dependents": "No",
        "tenure": "1",
        "PhoneService": "No",
        "MultipleLines": "No phone service",
        "InternetService": "DSL",
        "OnlineSecurity": "No",
        "OnlineBackup": "Yes",
        "DeviceProtection": "No",
        "TechSupport": "No",
        "StreamingTV": "No",
        "StreamingMovies": "No",
        "Contract": "Month-to-month",
        "PaperlessBilling": "Yes",
        "PaymentMethod": "Electronic check",
        "MonthlyCharges": "29.85",
        "TotalCharges": "29.85",
        "Churn": "No",
    }


class RawDataContractTest(unittest.TestCase):
    def test_full_telco_schema_is_accepted(self) -> None:
        require_raw_columns(RAW_COLUMNS)

    def test_missing_column_fails_before_processing_rows(self) -> None:
        columns = [column for column in RAW_COLUMNS if column != "Contract"]

        with self.assertRaises(ContractError) as context:
            require_raw_columns(columns)

        self.assertIn("Contract", str(context.exception))

    def test_total_charges_blank_is_preserved_for_model_imputation(self) -> None:
        row = valid_raw_row()
        row["TotalCharges"] = "   "

        normalized = normalize_raw_row(row, row_number=2)

        self.assertEqual(normalized["TotalCharges"], "")

    def test_numeric_and_text_values_are_normalized(self) -> None:
        row = valid_raw_row()
        row["customerID"] = " 7590-VHVEG "
        row["tenure"] = " 12 "
        row["MonthlyCharges"] = " 29.850 "

        normalized = normalize_raw_row(row, row_number=2)

        self.assertEqual(normalized["customerID"], "7590-VHVEG")
        self.assertEqual(normalized["tenure"], 12)
        self.assertEqual(normalized["MonthlyCharges"], 29.85)

    def test_unknown_churn_value_is_rejected_with_row_number(self) -> None:
        row = valid_raw_row()
        row["Churn"] = "MAYBE"

        with self.assertRaises(RowValidationError) as context:
            normalize_raw_row(row, row_number=7)

        self.assertEqual(context.exception.row_number, 7)
        self.assertIn("Churn", context.exception.reason)

    def test_malformed_non_empty_total_charges_is_rejected(self) -> None:
        row = valid_raw_row()
        row["TotalCharges"] = "not-a-number"

        with self.assertRaises(RowValidationError) as context:
            normalize_raw_row(row, row_number=3)

        self.assertIn("TotalCharges", context.exception.reason)

    def test_unknown_category_is_rejected(self) -> None:
        row = valid_raw_row()
        row["Contract"] = "Five years"

        with self.assertRaises(RowValidationError) as context:
            normalize_raw_row(row, row_number=4)

        self.assertIn("Contract", context.exception.reason)


if __name__ == "__main__":
    unittest.main()
