from __future__ import annotations

import unittest

from src.module_d.jobs.jt_d1_evaluation.mapper import evaluate_prediction
from src.module_d.jobs.jt_d1_evaluation.reducer import build_evaluation_report
from src.module_d.jobs.jt_d2_service_statistics.mapper import service_records
from src.module_d.jobs.jt_d2_service_statistics.reducer import (
    build_service_statistics,
)


def prediction_row(
    customer_id: str,
    prediction: str,
    actual: str = "",
    *,
    contract: str = "Month-to-month",
    internet: str = "DSL",
    payment: str = "Electronic check",
) -> dict[str, str]:
    return {
        "runId": "d-run",
        "modelVersion": "model-v1",
        "customerID": customer_id,
        "probability": "0.8" if prediction == "CHURN" else "0.1",
        "prediction": prediction,
        "riskLevel": "HIGH" if prediction == "CHURN" else "LOW",
        "actual": actual,
        "Contract": contract,
        "InternetService": internet,
        "PaymentMethod": payment,
        "tenure": "12",
    }


class EvaluationTest(unittest.TestCase):
    def test_confusion_matrix_and_metrics_are_calculated(self) -> None:
        rows = [
            prediction_row("c1", "CHURN", "Yes"),
            prediction_row("c2", "CHURN", "No"),
            prediction_row("c3", "STAY", "No"),
            prediction_row("c4", "STAY", "Yes"),
        ]

        counters = [evaluate_prediction(row) for row in rows]
        report = build_evaluation_report(counters, run_id="d-run", model_version="model-v1")

        self.assertEqual(report["confusionMatrix"], {"TP": 1, "FP": 1, "TN": 1, "FN": 1})
        self.assertEqual(report["metrics"]["accuracy"], 0.5)
        self.assertEqual(report["metrics"]["precision"], 0.5)
        self.assertEqual(report["metrics"]["recall"], 0.5)
        self.assertEqual(report["metrics"]["f1"], 0.5)

    def test_no_actual_labels_return_na_status_without_division_error(self) -> None:
        rows = [prediction_row("c1", "CHURN"), prediction_row("c2", "STAY")]

        report = build_evaluation_report(
            [evaluate_prediction(row) for row in rows],
            run_id="d-run",
            model_version="model-v1",
        )

        self.assertEqual(report["status"], "N/A")
        self.assertIsNone(report["metrics"]["accuracy"])
        self.assertEqual(report["evaluatedRows"], 0)

    def test_zero_division_metric_is_zero(self) -> None:
        rows = [prediction_row("c1", "STAY", "No")]

        report = build_evaluation_report(
            [evaluate_prediction(row) for row in rows],
            run_id="d-run",
            model_version="model-v1",
        )

        self.assertEqual(report["metrics"]["precision"], 0.0)
        self.assertEqual(report["metrics"]["recall"], 0.0)
        self.assertEqual(report["metrics"]["f1"], 0.0)


class ServiceStatisticsTest(unittest.TestCase):
    def test_service_statistics_count_total_churn_and_sort_stably(self) -> None:
        rows = [
            prediction_row("c1", "CHURN", "Yes", contract="One year"),
            prediction_row("c2", "STAY", "No", contract="Month-to-month"),
            prediction_row("c3", "CHURN", "Yes", contract="Month-to-month"),
        ]

        records = [record for row in rows for record in service_records(row)]
        report = build_service_statistics(records, run_id="d-run", model_version="model-v1")

        self.assertEqual(report["dimensions"], ["Contract", "InternetService", "PaymentMethod"])
        contract_rows = report["statistics"]["Contract"]
        self.assertEqual([item["category"] for item in contract_rows], ["Month-to-month", "One year"])
        self.assertEqual(contract_rows[0]["total"], 2)
        self.assertEqual(contract_rows[0]["churn"], 1)
        self.assertEqual(contract_rows[0]["churnRate"], 0.5)


if __name__ == "__main__":
    unittest.main()
