from __future__ import annotations

import csv
import io
import unittest

from src.common.streaming_protocol import decode_record
from src.module_d.streaming import run_d1_mapper, run_d1_reducer


DETAIL_COLUMNS = [
    "runId",
    "modelVersion",
    "processedAt",
    "sourceFile",
    "customerID",
    "probability",
    "prediction",
    "riskLevel",
    "actual",
    "Contract",
    "InternetService",
    "PaymentMethod",
    "tenure",
    "jobId",
    "inputPath",
    "featureSnapshot",
]


def detail_csv() -> str:
    output = io.StringIO()
    writer = csv.DictWriter(output, fieldnames=DETAIL_COLUMNS, lineterminator="\n")
    writer.writeheader()
    writer.writerow(
        {
            "runId": "stream-d",
            "modelVersion": "model-v1",
            "customerID": "c1",
            "prediction": "CHURN",
            "actual": "Yes",
            "riskLevel": "HIGH",
            "Contract": "Month-to-month",
            "InternetService": "DSL",
            "PaymentMethod": "Electronic check",
            "tenure": "12",
        }
    )
    return output.getvalue()


class ModuleDStreamingTest(unittest.TestCase):
    def test_d1_mapper_and_reducer_emit_one_evaluation_report(self) -> None:
        mapped = io.StringIO()
        run_d1_mapper(io.StringIO(detail_csv()), mapped)
        reduced = io.StringIO()

        run_d1_reducer(io.StringIO(mapped.getvalue()), reduced)

        key, report = decode_record(reduced.getvalue().strip())
        self.assertEqual(key, "EVALUATION")
        self.assertEqual(report["confusionMatrix"]["TP"], 1)
        self.assertEqual(report["runId"], "stream-d")


if __name__ == "__main__":
    unittest.main()
