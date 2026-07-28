from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

import numpy as np
import pandas as pd

from src.common.constants import FEATURE_COLUMNS
from src.common.exceptions import ContractError
from src.common.model_artifact import load_model_artifact
from src.module_b.training.train import train_model


FIXTURE = Path(__file__).parents[1] / "fixtures" / "telco_small.csv"


class ModelPipelineContractTest(unittest.TestCase):
    def setUp(self) -> None:
        self.temporary = tempfile.TemporaryDirectory()
        self.model_dir = Path(self.temporary.name) / "model"
        train_model(
            FIXTURE,
            self.model_dir,
            training_run_id="train-unit",
            model_version="model-unit-v1",
        )
        self.pipeline, self.metadata = load_model_artifact(
            self.model_dir / "churn_pipeline.joblib"
        )
        source = pd.read_csv(FIXTURE)
        self.row = source.loc[[0], FEATURE_COLUMNS].copy()

    def tearDown(self) -> None:
        self.temporary.cleanup()

    def test_feature_order_is_contract_driven(self) -> None:
        expected = self.pipeline.predict_proba(self.row)[:, 1]
        reversed_columns = self.row[list(reversed(FEATURE_COLUMNS))]
        actual = self.pipeline.predict_proba(reversed_columns)[:, 1]
        np.testing.assert_allclose(actual, expected)

    def test_unknown_category_is_accepted(self) -> None:
        unknown = self.row.copy()
        unknown["PaymentMethod"] = "Brand-new payment channel"
        probability = float(self.pipeline.predict_proba(unknown)[0, 1])
        self.assertGreaterEqual(probability, 0.0)
        self.assertLessEqual(probability, 1.0)

    def test_missing_numeric_value_is_imputed(self) -> None:
        missing = self.row.copy()
        missing["TotalCharges"] = np.nan
        probability = float(self.pipeline.predict_proba(missing)[0, 1])
        self.assertTrue(np.isfinite(probability))

    def test_artifact_contains_required_contract_fields(self) -> None:
        self.assertEqual(self.metadata["modelVersion"], "model-unit-v1")
        self.assertEqual(self.metadata["featureColumns"], FEATURE_COLUMNS)
        self.assertIn("threshold", self.metadata)
        self.assertIn("metrics", self.metadata)

    def test_model_version_mismatch_fails_fast(self) -> None:
        with self.assertRaises(ContractError):
            load_model_artifact(
                self.model_dir / "churn_pipeline.joblib",
                expected_model_version="wrong-version",
            )


if __name__ == "__main__":
    unittest.main()
