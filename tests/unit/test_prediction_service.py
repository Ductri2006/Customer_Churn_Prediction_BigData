from __future__ import annotations

import unittest
from decimal import Decimal
from pathlib import Path
from unittest.mock import patch

import numpy as np
import pandas as pd

from src.common.constants import FEATURE_COLUMNS
from src.serving.prediction_service import (
    PredictionService,
    PredictionValidationError,
    validate_prediction_payload,
)


class FakePipeline:
    def predict_proba(self, frame):
        self.columns = list(frame.columns)
        return [[0.2, 0.8]]


def valid_payload() -> dict[str, str]:
    return {
        "customerID": "web-001",
        "gender": "Female",
        "SeniorCitizen": "0",
        "Partner": "Yes",
        "Dependents": "No",
        "tenure": "12",
        "PhoneService": "Yes",
        "MultipleLines": "No",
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
        "MonthlyCharges": "70.5",
        "TotalCharges": "846.0",
    }


class PredictionServiceTest(unittest.TestCase):
    def setUp(self) -> None:
        self.pipeline = FakePipeline()
        self.service = PredictionService.from_components(
            self.pipeline,
            {"modelVersion": "model-web-v1", "threshold": 0.6},
        )

    def test_predict_uses_contract_feature_order_and_returns_result(self) -> None:
        result = self.service.predict(valid_payload(), source="FORM")

        self.assertEqual(self.pipeline.columns, FEATURE_COLUMNS)
        self.assertEqual(result["prediction"], "CHURN")
        self.assertEqual(result["riskLevel"], "HIGH")
        self.assertAlmostEqual(result["probability"], 0.8)
        self.assertEqual(result["customerID"], "web-001")
        self.assertEqual(result["source"], "FORM")
        self.assertEqual(result["modelVersion"], "model-web-v1")
        self.assertEqual(list(result["featureSnapshot"]), FEATURE_COLUMNS)
        self.assertIsInstance(result["requestId"], str)
        self.assertTrue(result["createdAt"].endswith("Z"))

    def test_form_prediction_does_not_require_customer_id(self) -> None:
        payload = valid_payload()
        del payload["customerID"]

        result = self.service.predict(payload, source="FORM")

        self.assertTrue(result["customerID"].startswith("anonymous-"))
        self.assertEqual(self.pipeline.columns, FEATURE_COLUMNS)

    def test_invalid_fields_are_reported_together(self) -> None:
        payload = valid_payload()
        payload["tenure"] = "-1"
        payload["Contract"] = "Weekly"

        with self.assertRaises(PredictionValidationError) as context:
            self.service.predict(payload, source="FORM")

        self.assertEqual(set(context.exception.fields), {"tenure", "Contract"})

    def test_validation_canonicalizes_categories_and_blank_total_charges(self) -> None:
        payload = valid_payload()
        payload["gender"] = "female"
        payload["TotalCharges"] = "   "

        normalized = validate_prediction_payload(payload)

        self.assertEqual(normalized["gender"], "Female")
        self.assertTrue(np.isnan(normalized["TotalCharges"]))

    def test_validation_collects_missing_and_malformed_fields(self) -> None:
        payload = valid_payload()
        del payload["customerID"]
        payload["MonthlyCharges"] = "not-a-number"
        payload["SeniorCitizen"] = "2"

        with self.assertRaises(PredictionValidationError) as context:
            validate_prediction_payload(payload)

        self.assertEqual(
            set(context.exception.fields),
            {"customerID", "MonthlyCharges", "SeniorCitizen"},
        )

    def test_non_finite_customer_id_is_rejected(self) -> None:
        payload = valid_payload()
        payload["customerID"] = np.nan

        with self.assertRaises(PredictionValidationError) as context:
            validate_prediction_payload(payload)

        self.assertIn("customerID", context.exception.fields)

    def test_pandas_missing_and_decimal_non_finite_customer_ids_are_rejected(
        self,
    ) -> None:
        for missing_value in (pd.NA, pd.NaT, Decimal("NaN"), Decimal("Infinity")):
            with self.subTest(value=missing_value):
                payload = valid_payload()
                payload["customerID"] = missing_value

                with self.assertRaises(PredictionValidationError) as context:
                    validate_prediction_payload(payload)

                self.assertIn("customerID", context.exception.fields)

    def test_textual_non_finite_words_remain_valid_customer_ids(self) -> None:
        payload = valid_payload()
        payload["customerID"] = "NaN"

        normalized = validate_prediction_payload(payload)

        self.assertEqual(normalized["customerID"], "NaN")

    def test_from_artifact_loads_pipeline_and_metadata(self) -> None:
        pipeline = FakePipeline()
        metadata = {"modelVersion": "artifact-v1", "threshold": 0.5}
        with patch(
            "src.serving.prediction_service.load_model_artifact",
            return_value=(pipeline, metadata),
        ) as loader:
            service = PredictionService.from_artifact(Path("model.joblib"))

        loader.assert_called_once_with(Path("model.joblib"))
        self.assertIs(service._pipeline, pipeline)
        self.assertEqual(service.metadata, metadata)


if __name__ == "__main__":
    unittest.main()
