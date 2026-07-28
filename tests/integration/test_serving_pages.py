from __future__ import annotations

import unittest
from pathlib import Path

from src.serving.app import create_app
from src.serving.mongo_repository import InMemoryRepository


class ServingPagesTest(unittest.TestCase):
    def setUp(self) -> None:
        self.client = create_app(
            repository=InMemoryRepository(),
            prediction_service=None,
            config={"TESTING": True},
        ).test_client()

    def test_all_five_pages_render(self) -> None:
        for path in ("/", "/dashboard", "/prediction", "/search", "/upload"):
            with self.subTest(path=path):
                response = self.client.get(path)
                self.assertEqual(response.status_code, 200)
                self.assertIn("Churn Predictor", response.text)

    def test_home_contains_approved_analytics_sections(self) -> None:
        response = self.client.get("/")

        self.assertEqual(response.status_code, 200)
        self.assertIn('id="overview-kpis"', response.text)
        self.assertIn('id="risk-summary"', response.text)
        self.assertIn("Dự đoán rời mạng", response.text)

    def test_dashboard_contains_chart_canvases(self) -> None:
        response = self.client.get("/dashboard")

        self.assertEqual(response.status_code, 200)
        for canvas_id in ("churn-chart", "contract-chart", "payment-chart", "risk-chart"):
            with self.subTest(canvas_id=canvas_id):
                self.assertIn(f'id="{canvas_id}"', response.text)

    def test_search_contains_filter_form_and_results(self) -> None:
        response = self.client.get("/search")

        self.assertEqual(response.status_code, 200)
        self.assertIn('id="search-form"', response.text)
        self.assertIn('id="search-results"', response.text)

    def test_dashboard_script_maps_canonical_confusion_matrix_keys(self) -> None:
        script = Path("src/serving/static/js/dashboard.js").read_text(encoding="utf-8")

        for key in ("TP", "FP", "TN", "FN"):
            with self.subTest(key=key):
                self.assertIn("matrix." + key, script)

    def test_prediction_page_loads_shared_common_script_once(self) -> None:
        response = self.client.get("/prediction")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.text.count("/static/js/common.js"), 1)

    def test_search_script_has_clear_unscored_customer_labels(self) -> None:
        script = Path("src/serving/static/js/search.js").read_text(encoding="utf-8")

        self.assertIn("Chưa có dự đoán", script)

    def test_dashboard_script_guards_stale_runs_and_missing_values(self) -> None:
        script = Path("src/serving/static/js/dashboard.js").read_text(encoding="utf-8")

        self.assertIn("requestSequence", script)
        self.assertIn("AbortController", script)
        self.assertIn("charts[id].destroy", script)
        self.assertIn("displayNumber", script)

    def test_common_percent_preserves_unavailable_values(self) -> None:
        script = Path("src/serving/static/js/common.js").read_text(encoding="utf-8")

        self.assertIn("value === null", script)
        self.assertIn("value === undefined", script)
        self.assertIn('return "-"', script)

    def test_unknown_api_route_returns_json_404(self) -> None:
        response = self.client.get("/api/does-not-exist")
        self.assertEqual(response.status_code, 404)
        self.assertEqual(response.get_json()["error"]["code"], "NOT_FOUND")

    def test_app_keeps_dependencies_and_upload_limit_in_extensions(self) -> None:
        app = create_app(
            repository=InMemoryRepository(),
            prediction_service=None,
            config={"TESTING": True, "UPLOAD_MAX_MB": 3},
        )
        self.assertIsInstance(app.extensions["repository"], InMemoryRepository)
        self.assertIsNone(app.extensions["prediction_service"])
        self.assertEqual(app.config["MAX_CONTENT_LENGTH"], 3 * 1024 * 1024)


if __name__ == "__main__":
    unittest.main()
