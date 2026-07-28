import unittest

from src.module_c.risk import classify_probability, risk_level


class RiskRulesTest(unittest.TestCase):
    def test_classification_uses_inclusive_model_threshold(self) -> None:
        self.assertEqual(classify_probability(0.499999, 0.5), "STAY")
        self.assertEqual(classify_probability(0.5, 0.5), "CHURN")

    def test_risk_boundaries_are_inclusive(self) -> None:
        self.assertEqual(risk_level(0.399999), "LOW")
        self.assertEqual(risk_level(0.4), "MEDIUM")
        self.assertEqual(risk_level(0.699999), "MEDIUM")
        self.assertEqual(risk_level(0.7), "HIGH")


if __name__ == "__main__":
    unittest.main()
