from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from src.common.exceptions import ContractError
from src.module_d.jobs.jt_d3_segment_statistics.mapper import segment_records
from src.module_d.jobs.jt_d3_segment_statistics.reducer import (
    build_segment_statistics,
    tenure_bucket,
)
from src.module_d.jobs.jt_d4_final_report.driver import run_d4


def row(tenure: str, risk: str, prediction: str = "CHURN") -> dict[str, str]:
    return {
        "runId": "d-run",
        "modelVersion": "model-v1",
        "customerID": f"c-{tenure}-{risk}",
        "prediction": prediction,
        "actual": "Yes" if prediction == "CHURN" else "No",
        "riskLevel": risk,
        "tenure": tenure,
        "Contract": "Month-to-month",
        "InternetService": "DSL",
        "PaymentMethod": "Electronic check",
    }


class SegmentStatisticsTest(unittest.TestCase):
    def test_tenure_boundaries_are_in_expected_buckets(self) -> None:
        expected = {
            0: "0-12",
            12: "0-12",
            13: "13-24",
            24: "13-24",
            25: "25-48",
            48: "25-48",
            49: "49+",
        }
        for value, bucket in expected.items():
            self.assertEqual(tenure_bucket(value), bucket)

    def test_segment_report_contains_tenure_and_risk_dimensions(self) -> None:
        rows = [row("12", "HIGH"), row("13", "LOW", prediction="STAY")]

        records = [record for item in rows for record in segment_records(item)]
        report = build_segment_statistics(records, run_id="d-run", model_version="model-v1")

        self.assertEqual(report["dimensions"], ["tenure", "riskLevel"])
        self.assertEqual(report["statistics"]["tenure"][0]["segment"], "0-12")
        self.assertEqual(report["statistics"]["riskLevel"][0]["segment"], "HIGH")


class FinalReportTest(unittest.TestCase):
    def _write_report(self, path: Path, payload: dict[str, object]) -> None:
        path.write_text(json.dumps(payload), encoding="utf-8")

    def test_d4_joins_all_reports_and_writes_manifest(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            d1 = root / "d1.json"
            d2 = root / "d2.json"
            d3 = root / "d3.json"
            output = root / "d4"
            common = {"runId": "d-run", "modelVersion": "model-v1"}
            self._write_report(d1, {**common, "status": "SUCCESS", "metrics": {}})
            self._write_report(d2, {**common, "statistics": {}})
            self._write_report(d3, {**common, "statistics": {}})

            report = run_d4(
                d1,
                d2,
                d3,
                output,
                run_id="d-run",
                model_version="model-v1",
            )

            self.assertEqual(report["status"], "SUCCESS")
            self.assertEqual(report["runId"], "d-run")
            self.assertTrue((output / "report_manifest.json").exists())
            self.assertTrue((output / "final_report.json").exists())
            self.assertTrue((output / "_SUCCESS").exists())

    def test_d4_rejects_mismatched_model_version(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            paths = [root / name for name in ("d1.json", "d2.json", "d3.json")]
            self._write_report(paths[0], {"runId": "d-run", "modelVersion": "model-v1"})
            self._write_report(paths[1], {"runId": "d-run", "modelVersion": "model-v2"})
            self._write_report(paths[2], {"runId": "d-run", "modelVersion": "model-v1"})

            with self.assertRaises(ContractError):
                run_d4(
                    paths[0],
                    paths[1],
                    paths[2],
                    root / "d4",
                    run_id="d-run",
                    model_version="model-v1",
                )


if __name__ == "__main__":
    unittest.main()
