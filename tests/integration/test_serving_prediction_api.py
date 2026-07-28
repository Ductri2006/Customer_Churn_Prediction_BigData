from __future__ import annotations

import unittest

from src.serving.app import create_app
from src.serving.mongo_repository import InMemoryRepository
from src.serving.prediction_service import PredictionValidationError


def valid_payload() -> dict[str, object]:
    return {
        "customerID": "7590-VHVEG",
        "SeniorCitizen": 0,
        "tenure": 12,
        "MonthlyCharges": 70.35,
        "TotalCharges": 844.2,
        "gender": "Female",
        "Partner": "Yes",
        "Dependents": "No",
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
    }


class FakePredictionService:
    metadata = {"modelVersion": "model-web-v1"}

    def predict(self, payload, *, source):
        return {
            "requestId": "request-1",
            "customerID": payload["customerID"],
            "source": source,
            "modelVersion": "model-web-v1",
            "probability": 0.8,
            "prediction": "CHURN",
            "riskLevel": "HIGH",
            "featureSnapshot": dict(payload),
            "createdAt": "2026-07-28T00:00:00Z",
        }


class InvalidPredictionService(FakePredictionService):
    def predict(self, payload, *, source):
        raise PredictionValidationError({"tenure": "invalid tenure"})


class ServingPredictionApiTest(unittest.TestCase):
    def test_predict_returns_created_and_persists_result(self) -> None:
        repository = InMemoryRepository()
        app = create_app(
            repository=repository,
            prediction_service=FakePredictionService(),
            config={"TESTING": True},
        )

        response = app.test_client().post("/api/predict", json=valid_payload())

        self.assertEqual(response.status_code, 201)
        body = response.get_json()
        self.assertEqual(body["requestId"], "request-1")
        self.assertEqual(body["source"], "FORM")
        self.assertEqual(repository.get_web_prediction("request-1"), body)

    def test_predict_without_service_returns_model_unavailable(self) -> None:
        app = create_app(
            repository=InMemoryRepository(),
            prediction_service=None,
            config={"TESTING": True},
        )

        response = app.test_client().post("/api/predict", json=valid_payload())

        self.assertEqual(response.status_code, 503)
        self.assertEqual(response.get_json()["error"]["code"], "MODEL_UNAVAILABLE")

    def test_predict_validation_error_returns_fields(self) -> None:
        app = create_app(
            repository=InMemoryRepository(),
            prediction_service=InvalidPredictionService(),
            config={"TESTING": True},
        )

        response = app.test_client().post("/api/predict", json=valid_payload())

        self.assertEqual(response.status_code, 400)
        error = response.get_json()["error"]
        self.assertEqual(error["code"], "VALIDATION_ERROR")
        self.assertEqual(error["fields"], {"tenure": "invalid tenure"})

    def test_predict_requires_json_object(self) -> None:
        app = create_app(
            repository=InMemoryRepository(),
            prediction_service=FakePredictionService(),
            config={"TESTING": True},
        )

        response = app.test_client().post(
            "/api/predict", data="[]", content_type="application/json"
        )

        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.get_json()["error"]["code"], "VALIDATION_ERROR")


if __name__ == "__main__":
    unittest.main()
