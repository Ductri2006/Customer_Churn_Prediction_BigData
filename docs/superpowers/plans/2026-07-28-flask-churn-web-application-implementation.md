# Flask Customer Churn Web Application Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build a five-page Flask web application that visualizes MongoDB serving data, performs single-customer and CSV batch churn predictions with the trained Logistic Regression artifact, and preserves the existing Hadoop pipeline contracts.

**Architecture:** Keep Flask routes thin by introducing a `PredictionService` for validation/inference and extending the repository interface for MongoDB serving collections. Jinja renders the five page shells, page-specific JavaScript calls JSON APIs, Chart.js renders analytics, and all runtime data comes from MongoDB or the loaded model artifact rather than hard-coded values.

**Tech Stack:** Python 3.11, Flask 3, Jinja, PyMongo, pandas, scikit-learn/joblib, Chart.js, HTML5, CSS3, vanilla JavaScript, `unittest`, PowerShell.

---

## File Structure

### New backend files

- `src/serving/prediction_service.py`: form/CSV validation, model loading and inference.
- `src/serving/upload_service.py`: CSV batch prediction, rejected rows and upload summaries.

### Modified backend files

- `src/serving/mongo_repository.py`: five serving collections, aggregation and search methods.
- `src/serving/import_reports.py`: import cleaned customers in addition to prediction/report data.
- `src/serving/app.py`: app factory, page routes, JSON APIs and error handlers.

### New templates

- `src/serving/templates/base.html`: shared navigation, metadata and footer.
- `src/serving/templates/home.html`: overview KPIs and risk summary.
- `src/serving/templates/dashboard.html`: metrics, charts and confusion matrix.
- `src/serving/templates/prediction.html`: 19-feature customer form and result panel.
- `src/serving/templates/search.html`: filters and results table.
- `src/serving/templates/upload.html`: CSV upload and job result panels.

### Frontend assets

- `src/serving/static/style.css`: approved blue reference design and responsive rules.
- `src/serving/static/js/common.js`: fetch/error/format helpers and mobile navigation.
- `src/serving/static/js/home.js`: load overview and risk KPIs.
- `src/serving/static/js/dashboard.js`: run selection and Chart.js rendering.
- `src/serving/static/js/prediction.js`: submit form and render prediction result.
- `src/serving/static/js/search.js`: filters, pagination-sized results and export URL.
- `src/serving/static/js/upload.js`: multipart upload and summary rendering.

### Runtime and documentation

- `scripts/run_web.ps1`: beginner-friendly Flask launcher with model/Mongo parameters.
- `README.md`: exact import, launch and Compass instructions.

### Tests and fixtures

- `tests/unit/test_prediction_service.py`.
- `tests/unit/test_serving_repository.py`.
- `tests/unit/test_upload_service.py`.
- `tests/integration/test_serving_pages.py`.
- `tests/integration/test_serving_prediction_api.py`.
- `tests/integration/test_serving_analytics_api.py`.
- `tests/integration/test_serving_upload_api.py`.
- `tests/fixtures/web_batch_partial.csv`.

---

### Task 1: Customer Payload Validation and Model Inference

**Files:**
- Create: `src/serving/prediction_service.py`
- Create: `tests/unit/test_prediction_service.py`

- [ ] **Step 1: Write failing validation and inference tests**

Create tests using a fake pipeline so the unit suite does not load a real artifact:

```python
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

    def test_predict_uses_contract_feature_order(self) -> None:
        result = self.service.predict(valid_payload(), source="FORM")
        self.assertEqual(self.pipeline.columns, FEATURE_COLUMNS)
        self.assertEqual(result["prediction"], "CHURN")
        self.assertEqual(result["riskLevel"], "HIGH")
        self.assertAlmostEqual(result["probability"], 0.8)

    def test_invalid_fields_are_reported_together(self) -> None:
        payload = valid_payload()
        payload["tenure"] = "-1"
        payload["Contract"] = "Weekly"
        with self.assertRaises(PredictionValidationError) as context:
            self.service.predict(payload, source="FORM")
        self.assertEqual(
            set(context.exception.fields),
            {"tenure", "Contract"},
        )
```

- [ ] **Step 2: Run the tests and verify RED**

Run:

```powershell
.\.venv\Scripts\python.exe -m unittest tests.unit.test_prediction_service -v
```

Expected: import failure because `src.serving.prediction_service` does not exist.

- [ ] **Step 3: Implement the prediction service**

Implement these public contracts:

```python
class PredictionValidationError(ValueError):
    def __init__(self, fields: dict[str, str]) -> None:
        self.fields = fields
        super().__init__("Dữ liệu khách hàng chưa hợp lệ")


class PredictionService:
    def __init__(self, pipeline: Any, metadata: dict[str, Any]) -> None:
        self._pipeline = pipeline
        self.metadata = metadata

    @classmethod
    def from_artifact(cls, model_path: Path) -> "PredictionService":
        pipeline, metadata = load_model_artifact(model_path)
        return cls.from_components(pipeline, metadata)

    @classmethod
    def from_components(
        cls,
        pipeline: Any,
        metadata: Mapping[str, Any],
    ) -> "PredictionService":
        return cls(pipeline, dict(metadata))

    def predict(self, payload: Mapping[str, Any], *, source: str) -> dict[str, Any]:
        normalized = validate_prediction_payload(payload)
        frame = pd.DataFrame(
            [[normalized[column] for column in FEATURE_COLUMNS]],
            columns=FEATURE_COLUMNS,
        )
        probability = float(self._pipeline.predict_proba(frame)[0, 1])
        threshold = float(self.metadata["threshold"])
        return {
            "requestId": str(uuid4()),
            "customerID": normalized["customerID"],
            "source": source,
            "modelVersion": str(self.metadata["modelVersion"]),
            "probability": probability,
            "prediction": classify_probability(probability, threshold),
            "riskLevel": risk_level(probability),
            "featureSnapshot": {
                column: normalized[column] for column in FEATURE_COLUMNS
            },
            "createdAt": utc_now_iso(),
        }
```

`validate_prediction_payload` must accumulate field errors, accept blank `TotalCharges` as `numpy.nan`, enforce non-negative numeric values, enforce `SeniorCitizen` in `{0, 1}`, canonicalize categories with `CATEGORY_VALUES`, and return `customerID` plus all `FEATURE_COLUMNS`.

- [ ] **Step 4: Run prediction service tests and verify GREEN**

Run:

```powershell
.\.venv\Scripts\python.exe -m unittest tests.unit.test_prediction_service -v
```

Expected: all prediction service tests pass.

- [ ] **Step 5: Commit Task 1**

```powershell
git add src/serving/prediction_service.py tests/unit/test_prediction_service.py
git commit -m "feat(web): add customer prediction service"
```

---

### Task 2: Serving Repository Collections and Analytics

**Files:**
- Modify: `src/serving/mongo_repository.py`
- Create: `tests/unit/test_serving_repository.py`
- Modify: `tests/unit/test_serving_documents.py`

- [ ] **Step 1: Write failing document and repository tests**

Cover stable keys and separation of batch/web data:

```python
class ServingRepositoryTest(unittest.TestCase):
    def setUp(self) -> None:
        self.repository = InMemoryRepository()
        self.repository.upsert_clean_customer(
            {"runId": "run-1", "customerID": "c-1", "Churn": "Yes"}
        )
        self.repository.upsert_clean_customer(
            {"runId": "run-1", "customerID": "c-2", "Churn": "No"}
        )
        self.repository.upsert_customer(
            {
                "runId": "run-1",
                "customerID": "c-1",
                "prediction": "CHURN",
                "riskLevel": "HIGH",
            }
        )

    def test_overview_uses_cleaned_total_and_batch_risk(self) -> None:
        overview = self.repository.get_overview("run-1")
        self.assertEqual(overview["totalCustomers"], 2)
        self.assertEqual(overview["actualChurned"], 1)
        self.assertEqual(overview["riskCounts"]["HIGH"], 1)

    def test_search_keeps_unscored_clean_customer(self) -> None:
        rows = self.repository.search_serving_customers("run-1", {})
        by_id = {row["customerID"]: row for row in rows}
        self.assertEqual(by_id["c-2"]["prediction"], "")

    def test_web_prediction_does_not_change_batch_overview(self) -> None:
        self.repository.save_web_prediction(
            {
                "requestId": "request-1",
                "customerID": "c-2",
                "prediction": "CHURN",
                "riskLevel": "HIGH",
            }
        )
        overview = self.repository.get_overview("run-1")
        self.assertEqual(overview["scoredCustomers"], 1)
```

- [ ] **Step 2: Run repository tests and verify RED**

Run:

```powershell
.\.venv\Scripts\python.exe -m unittest tests.unit.test_serving_documents tests.unit.test_serving_repository -v
```

Expected: missing methods such as `upsert_clean_customer` and `get_overview`.

- [ ] **Step 3: Extend repository documents and protocol**

Add stable document builders:

```python
def clean_customer_document(row: dict[str, Any]) -> dict[str, Any]:
    run_id = str(row.get("runId") or "").strip()
    customer_id = str(row.get("customerID") or "").strip()
    if not run_id or not customer_id:
        raise ValueError("Clean customer cần runId và customerID")
    return {"_id": f"{run_id}:{customer_id}", **deepcopy(row)}


def web_prediction_document(row: dict[str, Any]) -> dict[str, Any]:
    request_id = str(row.get("requestId") or "").strip()
    if not request_id:
        raise ValueError("Web prediction cần requestId")
    return {"_id": request_id, **deepcopy(row)}


def upload_job_document(row: dict[str, Any]) -> dict[str, Any]:
    upload_id = str(row.get("uploadId") or "").strip()
    if not upload_id:
        raise ValueError("Upload job cần uploadId")
    return {"_id": upload_id, **deepcopy(row)}
```

Extend `Repository`, `InMemoryRepository` and `PyMongoRepository` with:

- `upsert_clean_customer`.
- `save_web_prediction`.
- `get_web_prediction`.
- `save_upload_job`.
- `get_upload_job`.
- `get_overview`.
- `get_dashboard`.
- `search_serving_customers`.

MongoDB collections must be named `cleaned_customers`, `prediction_details`, `evaluation_reports`, `web_predictions` and `upload_jobs`. Create these exact indexes:

- `cleaned_customers`: unique `(runId, customerID)`, plus `customerID` and `Churn`.
- `prediction_details`: unique `(runId, customerID)`, plus `(runId, riskLevel)` and `(runId, prediction)`.
- `evaluation_reports`: unique `runId`.
- `web_predictions`: `customerID`, `createdAt`, `uploadId`, `prediction` and `riskLevel`.
- `upload_jobs`: `createdAt` and `status`.

- [ ] **Step 4: Implement deterministic overview and search merging**

`get_overview(run_id)` returns:

```python
{
    "runId": run_id,
    "totalCustomers": total,
    "actualChurned": churned,
    "actualStayed": total - churned,
    "actualChurnRate": round(churned / total, 6) if total else 0.0,
    "scoredCustomers": sum(risk_counts.values()),
    "riskCounts": {
        "HIGH": risk_counts.get("HIGH", 0),
        "MEDIUM": risk_counts.get("MEDIUM", 0),
        "LOW": risk_counts.get("LOW", 0),
    },
}
```

`search_serving_customers` loads cleaned customer rows for the run, merges batch predictions by `customerID`, leaves missing prediction fields as empty strings, applies the approved filters and returns at most 1000 sorted rows.

- [ ] **Step 5: Run repository tests and the existing serving tests**

Run:

```powershell
.\.venv\Scripts\python.exe -m unittest tests.unit.test_serving_documents tests.unit.test_serving_repository tests.integration.test_serving_api -v
```

Expected: all tests pass and existing APIs remain compatible.

- [ ] **Step 6: Commit Task 2**

```powershell
git add src/serving/mongo_repository.py tests/unit/test_serving_documents.py tests/unit/test_serving_repository.py
git commit -m "feat(web): extend MongoDB serving repository"
```

---

### Task 3: Import Cleaned Customers into MongoDB

**Files:**
- Modify: `src/serving/import_reports.py`
- Create: `tests/integration/test_serving_import.py`
- Create: `tests/fixtures/serving_cleaned_small.csv`
- Create: `tests/fixtures/serving_prediction_small.csv`
- Create: `tests/fixtures/serving_report_small.json`
- Modify: `README.md`

- [ ] **Step 1: Write failing importer tests**

Use `InMemoryRepository` injection so the test does not require MongoDB:

```python
class ServingImportTest(unittest.TestCase):
    def test_import_run_adds_cleaned_prediction_and_report_documents(self) -> None:
        repository = InMemoryRepository()
        result = import_run(
            Path("tests/fixtures/serving_cleaned_small.csv"),
            Path("tests/fixtures/serving_prediction_small.csv"),
            Path("tests/fixtures/serving_report_small.json"),
            repository=repository,
        )
        self.assertEqual(result["cleanedCustomersUpserted"], 4)
        self.assertEqual(result["predictionsUpserted"], 4)
        self.assertEqual(result["reportsUpserted"], 1)
        self.assertEqual(repository.get_overview("run-1")["totalCustomers"], 4)
```

- [ ] **Step 2: Run importer test and verify RED**

Run:

```powershell
.\.venv\Scripts\python.exe -m unittest tests.integration.test_serving_import -v
```

Expected: `import_run` does not accept a cleaned CSV or repository injection.

- [ ] **Step 3: Extend the importer contract**

Change the public signature to:

```python
def import_run(
    cleaned_customers: Path,
    prediction_detail: Path,
    final_report: Path,
    *,
    repository: Repository,
) -> dict[str, int | str]:
```

Read the final report first to obtain `runId`. For each cleaned CSV row, add `runId` and `importedAt`, then call `upsert_clean_customer`. Import prediction rows and the final report with the existing stable keys.

The CLI must require:

```text
--cleaned-customers
--prediction-detail
--final-report
--mongo-uri
--database
```

- [ ] **Step 4: Run importer and serving regression tests**

Run:

```powershell
.\.venv\Scripts\python.exe -m unittest tests.integration.test_serving_import tests.unit.test_serving_documents tests.unit.test_serving_repository -v
```

Expected: all tests pass.

- [ ] **Step 5: Document the exact Compass import command**

Update `README.md` with:

```powershell
.\.venv\Scripts\python.exe -m src.serving.import_reports `
  --cleaned-customers artifacts\concept1\runs\demo-local-001\module-a\valid\valid.csv `
  --prediction-detail artifacts\concept1\runs\demo-local-001\module-c\details\prediction_detail.csv `
  --final-report artifacts\concept1\runs\demo-local-001\module-d\reports\final_report.json `
  --mongo-uri mongodb://localhost:27017 `
  --database customer_churn
```

- [ ] **Step 6: Commit Task 3**

```powershell
git add src/serving/import_reports.py tests/integration/test_serving_import.py tests/fixtures/serving_cleaned_small.csv tests/fixtures/serving_prediction_small.csv tests/fixtures/serving_report_small.json README.md
git commit -m "feat(web): import cleaned customers into MongoDB"
```

---

### Task 4: Flask App Factory, Page Routes and Error Contract

**Files:**
- Modify: `src/serving/app.py`
- Create: `src/serving/templates/base.html`
- Create: `src/serving/templates/home.html`
- Create: `src/serving/templates/dashboard.html`
- Create: `src/serving/templates/prediction.html`
- Create: `src/serving/templates/search.html`
- Create: `src/serving/templates/upload.html`
- Create: `tests/integration/test_serving_pages.py`

- [ ] **Step 1: Write failing page route tests**

```python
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

    def test_unknown_api_route_returns_json_404(self) -> None:
        response = self.client.get("/api/does-not-exist")
        self.assertEqual(response.status_code, 404)
        self.assertEqual(response.get_json()["error"]["code"], "NOT_FOUND")
```

- [ ] **Step 2: Run page tests and verify RED**

Run:

```powershell
.\.venv\Scripts\python.exe -m unittest tests.integration.test_serving_pages -v
```

Expected: `create_app` has no `prediction_service`/`config` arguments and four page routes are missing.

- [ ] **Step 3: Refactor the app factory without breaking current APIs**

Use this signature:

```python
def create_app(
    repository: Repository | None = None,
    prediction_service: PredictionService | None = None,
    config: Mapping[str, Any] | None = None,
) -> Flask:
```

Store dependencies in `app.extensions`, set `MAX_CONTENT_LENGTH` from `UPLOAD_MAX_MB`, and catch Mongo/model initialization failures so HTML pages still render. Register page routes with endpoint names `home`, `dashboard_page`, `prediction_page`, `search_page` and `upload_page`.

Register API error handlers that return:

```python
def api_error(code: str, message: str, status: int, fields=None):
    payload = {"error": {"code": code, "message": message}}
    if fields:
        payload["error"]["fields"] = fields
    return jsonify(payload), status
```

- [ ] **Step 4: Add the shared template shell**

`base.html` must contain the approved navigation labels and blocks:

```html
<nav class="topbar" aria-label="Điều hướng chính">
  <a class="brand" href="{{ url_for('home') }}">Churn Predictor</a>
  <button class="nav-toggle" type="button" aria-expanded="false">Menu</button>
  <div class="nav-links">
    <a href="{{ url_for('home') }}">Trang chủ</a>
    <a href="{{ url_for('dashboard_page') }}">Dashboard</a>
    <a href="{{ url_for('prediction_page') }}">Dự đoán</a>
    <a href="{{ url_for('search_page') }}">Tìm kiếm</a>
    <a href="{{ url_for('upload_page') }}">Upload</a>
  </div>
</nav>
<main class="page-shell">{% block content %}{% endblock %}</main>
```

Each page template extends `base.html`, includes one unique `<h1>`, and loads only its page-specific JavaScript through a `scripts` block.

- [ ] **Step 5: Run page and existing API tests**

Run:

```powershell
.\.venv\Scripts\python.exe -m unittest tests.integration.test_serving_pages tests.integration.test_serving_api -v
```

Expected: all page routes and existing APIs pass.

- [ ] **Step 6: Commit Task 4**

```powershell
git add src/serving/app.py src/serving/templates tests/integration/test_serving_pages.py
git commit -m "feat(web): add five Flask page routes"
```

---

### Task 5: Single-Customer Prediction API and Page

**Files:**
- Modify: `src/serving/app.py`
- Modify: `src/serving/templates/prediction.html`
- Create: `src/serving/static/js/common.js`
- Create: `src/serving/static/js/prediction.js`
- Create: `tests/integration/test_serving_prediction_api.py`

- [ ] **Step 1: Write failing prediction API tests**

```python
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


class PredictionApiTest(unittest.TestCase):
    def setUp(self) -> None:
        self.repository = InMemoryRepository()
        app = create_app(
            self.repository,
            FakePredictionService(),
            {"TESTING": True},
        )
        self.client = app.test_client()

    def test_prediction_is_returned_and_persisted(self) -> None:
        response = self.client.post("/api/predict", json=valid_payload())
        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.get_json()["prediction"], "CHURN")
        self.assertEqual(
            self.repository.get_web_prediction("request-1")["customerID"],
            "web-001",
        )

    def test_missing_model_returns_503(self) -> None:
        app = create_app(self.repository, None, {"TESTING": True})
        response = app.test_client().post("/api/predict", json=valid_payload())
        self.assertEqual(response.status_code, 503)
        self.assertEqual(response.get_json()["error"]["code"], "MODEL_UNAVAILABLE")
```

- [ ] **Step 2: Run prediction API tests and verify RED**

Run:

```powershell
.\.venv\Scripts\python.exe -m unittest tests.integration.test_serving_prediction_api -v
```

Expected: `/api/predict` and `get_web_prediction` are missing.

- [ ] **Step 3: Implement `POST /api/predict`**

The route must:

1. Require JSON object input.
2. Return `503 MODEL_UNAVAILABLE` when the service is absent.
3. Call `service.predict(payload, source="FORM")`.
4. Convert `PredictionValidationError` to `400 VALIDATION_ERROR` with `fields`.
5. Save the result with `repository.save_web_prediction`.
6. Return the saved result with HTTP 201.

- [ ] **Step 4: Build the complete prediction form**

Use input `name` values matching `customerID` and all `FEATURE_COLUMNS`. Select options must use the canonical English values required by the model while labels remain Vietnamese. Add `aria-describedby` error elements for every field and one result panel containing prediction, probability, risk, model version and timestamp.

`prediction.js` serializes the form with `FormData`, converts it to JSON, submits to `/api/predict`, renders field errors safely with `textContent`, and uses these result classes:

```javascript
function resultTone(prediction) {
  return prediction === "CHURN" ? "result-danger" : "result-success";
}

function percentage(value) {
  return `${(Number(value) * 100).toFixed(1)}%`;
}
```

- [ ] **Step 5: Run prediction tests**

Run:

```powershell
.\.venv\Scripts\python.exe -m unittest tests.unit.test_prediction_service tests.integration.test_serving_prediction_api tests.integration.test_serving_pages -v
```

Expected: all tests pass.

- [ ] **Step 6: Commit Task 5**

```powershell
git add src/serving/app.py src/serving/templates/prediction.html src/serving/static/js/common.js src/serving/static/js/prediction.js tests/integration/test_serving_prediction_api.py
git commit -m "feat(web): add realtime churn prediction page"
```

---

### Task 6: Overview, Dashboard and Search APIs

**Files:**
- Modify: `src/serving/app.py`
- Create: `tests/integration/test_serving_analytics_api.py`

- [ ] **Step 1: Write failing analytics API tests**

Seed `InMemoryRepository` with cleaned customers, batch predictions and one final report, then assert:

```python
def test_overview_returns_real_customer_and_risk_counts(self) -> None:
    response = self.client.get("/api/overview?runId=run-1")
    payload = response.get_json()
    self.assertEqual(response.status_code, 200)
    self.assertEqual(payload["totalCustomers"], 2)
    self.assertEqual(payload["actualChurned"], 1)
    self.assertEqual(payload["riskCounts"]["HIGH"], 1)


def test_dashboard_combines_overview_and_final_report(self) -> None:
    response = self.client.get("/api/dashboard?runId=run-1")
    payload = response.get_json()
    self.assertEqual(payload["runId"], "run-1")
    self.assertIn("evaluation", payload)
    self.assertIn("overview", payload)


def test_search_keeps_customer_without_prediction(self) -> None:
    response = self.client.get("/api/search?runId=run-1&q=c-2")
    item = response.get_json()["items"][0]
    self.assertEqual(item["customerID"], "c-2")
    self.assertEqual(item["prediction"], "")
```

- [ ] **Step 2: Run analytics tests and verify RED**

Run:

```powershell
.\.venv\Scripts\python.exe -m unittest tests.integration.test_serving_analytics_api -v
```

Expected: overview, dashboard and search endpoints return 404.

- [ ] **Step 3: Implement analytics endpoints**

Add:

- `GET /api/overview?runId=<id>`.
- `GET /api/dashboard?runId=<id>`.
- `GET /api/search?runId=<id>&q=<id>&Contract=<value>&InternetService=<value>&PaymentMethod=<value>&Churn=<value>&prediction=<value>&riskLevel=<value>`.

If `runId` is omitted, choose the first item from `repository.list_runs()`. If no runs exist, return zero-value overview and an empty search list instead of 500. Return `404 RUN_NOT_FOUND` only when a non-empty explicit runId does not exist.

- [ ] **Step 4: Preserve old customer endpoints**

Keep `/api/runs/<run_id>/customers` and CSV export unchanged for external compatibility. Internally they may continue querying `prediction_details`; the new `/api/search` endpoint owns combined cleaned/prediction search behavior.

- [ ] **Step 5: Run analytics and existing API tests**

Run:

```powershell
.\.venv\Scripts\python.exe -m unittest tests.integration.test_serving_analytics_api tests.integration.test_serving_api -v
```

Expected: all tests pass.

- [ ] **Step 6: Commit Task 6**

```powershell
git add src/serving/app.py tests/integration/test_serving_analytics_api.py
git commit -m "feat(web): add overview dashboard and search APIs"
```

---

### Task 7: Approved Blue Dashboard Interface

**Files:**
- Modify: `src/serving/templates/base.html`
- Modify: `src/serving/templates/home.html`
- Modify: `src/serving/templates/dashboard.html`
- Modify: `src/serving/templates/search.html`
- Replace: `src/serving/static/style.css`
- Modify: `src/serving/static/js/common.js`
- Create: `src/serving/static/js/home.js`
- Create: `src/serving/static/js/dashboard.js`
- Create: `src/serving/static/js/search.js`
- Modify: `tests/integration/test_serving_pages.py`

- [ ] **Step 1: Add failing template structure assertions**

Assert the approved screen structure without coupling tests to decorative CSS:

```python
def test_home_contains_kpi_and_risk_regions(self) -> None:
    response = self.client.get("/")
    self.assertIn('id="overview-kpis"', response.text)
    self.assertIn('id="risk-summary"', response.text)
    self.assertIn("Dự đoán rời đi", response.text)


def test_dashboard_contains_chart_canvases(self) -> None:
    response = self.client.get("/dashboard")
    for chart_id in (
        "churn-chart",
        "contract-chart",
        "payment-chart",
        "risk-chart",
    ):
        self.assertIn(f'id="{chart_id}"', response.text)


def test_search_contains_filters_and_results_table(self) -> None:
    response = self.client.get("/search")
    self.assertIn('id="search-form"', response.text)
    self.assertIn('id="search-results"', response.text)
```

- [ ] **Step 2: Run page tests and verify RED**

Run:

```powershell
.\.venv\Scripts\python.exe -m unittest tests.integration.test_serving_pages -v
```

Expected: approved KPI/chart/search element IDs are missing.

- [ ] **Step 3: Implement the visual design tokens and responsive layout**

Define one light theme:

```css
:root {
  --primary: #1677ee;
  --primary-dark: #0e5fc5;
  --danger: #dc3545;
  --success: #198754;
  --warning: #f5b700;
  --info: #16b8d4;
  --ink: #20252b;
  --muted: #68717d;
  --surface: #ffffff;
  --canvas: #f4f7fb;
  --line: #d9e0e8;
  --radius: 8px;
  --shadow: 0 8px 24px rgba(25, 55, 90, 0.10);
}
```

Desktop requirements:

- Top navigation no taller than 72px.
- Main content maximum width 1280px.
- Four KPI cards in one row.
- Dashboard charts in a two-column grid.
- Search filters in four columns.

Mobile requirements below 768px:

- Toggle navigation.
- One-column page sections.
- KPI grid reduces to two columns below 768px and one below 480px.
- Tables scroll horizontally.
- Form buttons remain at least 44px high.

- [ ] **Step 4: Implement safe data loading and Chart.js rendering**

`common.js` exports browser-global helpers:

```javascript
window.ChurnApp = {
  async fetchJson(url, options = {}) {
    const response = await fetch(url, options);
    const payload = await response.json();
    if (!response.ok) throw new Error(payload.error?.message || "Yêu cầu thất bại");
    return payload;
  },
  number(value) {
    return new Intl.NumberFormat("vi-VN").format(Number(value || 0));
  },
  percent(value) {
    return `${(Number(value || 0) * 100).toFixed(1)}%`;
  },
};
```

`dashboard.js` destroys previous Chart instances before recreating them when run selection changes. Use Chart.js from `https://cdn.jsdelivr.net/npm/chart.js@4.4.7/dist/chart.umd.min.js` in `base.html`, keep labels in Vietnamese, and display an error panel if the library is unavailable.

`search.js` builds table cells with `document.createElement` and `textContent`; it must not inject CSV/customer values through `innerHTML`.

- [ ] **Step 5: Run page and analytics API tests**

Run:

```powershell
.\.venv\Scripts\python.exe -m unittest tests.integration.test_serving_pages tests.integration.test_serving_analytics_api -v
```

Expected: all tests pass.

- [ ] **Step 6: Commit Task 7**

```powershell
git add src/serving/templates src/serving/static tests/integration/test_serving_pages.py
git commit -m "feat(web): build approved churn dashboard interface"
```

---

### Task 8: CSV Upload Batch Prediction

**Files:**
- Create: `src/serving/upload_service.py`
- Modify: `src/serving/app.py`
- Modify: `src/serving/templates/upload.html`
- Create: `src/serving/static/js/upload.js`
- Create: `tests/unit/test_upload_service.py`
- Create: `tests/integration/test_serving_upload_api.py`
- Create: `tests/fixtures/web_batch_partial.csv`

- [ ] **Step 1: Create a partial-success fixture and failing service tests**

The fixture contains the Telco batch header, one valid customer and one row with negative tenure. Test:

```python
class UploadServiceTest(unittest.TestCase):
    def test_partial_upload_saves_valid_rows_and_rejected_csv(self) -> None:
        repository = InMemoryRepository()
        service = UploadService(
            prediction_service=FakePredictionService(),
            repository=repository,
            artifact_root=self.artifact_root,
            max_rows=10000,
        )
        result = service.process(FIXTURE, original_filename="customers.csv")
        self.assertEqual(result["status"], "PARTIAL_SUCCESS")
        self.assertEqual(result["totalRows"], 2)
        self.assertEqual(result["successRows"], 1)
        self.assertEqual(result["rejectedRows"], 1)
        self.assertTrue(Path(result["rejectedPath"]).is_file())
```

- [ ] **Step 2: Run upload service tests and verify RED**

Run:

```powershell
.\.venv\Scripts\python.exe -m unittest tests.unit.test_upload_service -v
```

Expected: `UploadService` does not exist.

- [ ] **Step 3: Implement upload processing**

`UploadService.process` must:

1. Generate UUID `uploadId`.
2. Validate that `BATCH_REQUIRED_COLUMNS` are present.
3. Reject files beyond `max_rows` before inference completes.
4. Call `prediction_service.predict(row, source="UPLOAD")` for each row.
5. Add `uploadId` to successful results and save them with `save_web_prediction`.
6. Convert validation failures into rows with `rowNumber`, `customerID`, `errorReason` and serialized `rawRecord`.
7. Write rejected rows atomically to `WEB_ARTIFACT_ROOT/uploads/<uploadId>/rejected.csv`.
8. Save the final `upload_jobs` document.

Return the upload job plus `rejectedPath` for server-side download routing.

- [ ] **Step 4: Write failing upload API tests**

```python
def test_csv_upload_returns_job_summary(self) -> None:
    with FIXTURE.open("rb") as handle:
        response = self.client.post(
            "/api/upload",
            data={"file": (handle, "customers.csv")},
            content_type="multipart/form-data",
        )
    self.assertEqual(response.status_code, 201)
    self.assertEqual(response.get_json()["status"], "PARTIAL_SUCCESS")


def test_non_csv_upload_is_rejected(self) -> None:
    response = self.client.post(
        "/api/upload",
        data={"file": (io.BytesIO(b"text"), "customers.txt")},
        content_type="multipart/form-data",
    )
    self.assertEqual(response.status_code, 400)
    self.assertEqual(response.get_json()["error"]["code"], "INVALID_FILE")
```

- [ ] **Step 5: Implement upload routes and page behavior**

Add:

- `POST /api/upload`.
- `GET /api/uploads/<upload_id>`.
- `GET /api/uploads/<upload_id>/rejected.csv`.

Use `secure_filename`, require `.csv`, honor Flask `MAX_CONTENT_LENGTH`, and never accept a client-provided output path. `upload.js` submits `FormData`, shows total/success/rejected KPIs, displays model version and enables the rejected download button only when rejected rows exist.

- [ ] **Step 6: Run upload tests**

Run:

```powershell
.\.venv\Scripts\python.exe -m unittest tests.unit.test_upload_service tests.integration.test_serving_upload_api tests.integration.test_serving_pages -v
```

Expected: all tests pass.

- [ ] **Step 7: Commit Task 8**

```powershell
git add src/serving/upload_service.py src/serving/app.py src/serving/templates/upload.html src/serving/static/js/upload.js tests/unit/test_upload_service.py tests/integration/test_serving_upload_api.py tests/fixtures/web_batch_partial.csv
git commit -m "feat(web): add CSV batch prediction upload"
```

---

### Task 9: Beginner Launcher and Documentation

**Files:**
- Create: `scripts/run_web.ps1`
- Modify: `README.md`
- Modify: `docs/hadoop_wsl_setup_vi.md`

- [ ] **Step 1: Add a PowerShell launcher**

Implement parameters:

```powershell
param(
    [Parameter(Mandatory = $true)][string]$ModelPath,
    [string]$MongoUri = "mongodb://localhost:27017",
    [string]$Database = "customer_churn",
    [int]$Port = 5000,
    [int]$UploadMaxMb = 10,
    [int]$UploadMaxRows = 10000
)
```

The script resolves the repository root, verifies `.venv\Scripts\python.exe` and the model file, sets `MODEL_PATH`, `MONGO_URI`, `MONGO_DATABASE`, `PORT`, `UPLOAD_MAX_MB`, `UPLOAD_MAX_ROWS` and `WEB_ARTIFACT_ROOT`, then runs:

```powershell
& $python -m src.serving.app
```

It must stop with a Vietnamese error when the model path does not exist.

- [ ] **Step 2: Document the complete beginner workflow**

Document these ordered commands:

1. Run Concept 1 local or Hadoop.
2. Import cleaned customers, predictions and report into MongoDB.
3. Open Compass at `mongodb://localhost:27017`.
4. Start the web app with `scripts/run_web.ps1`.
5. Open `http://127.0.0.1:5000`.

Explain that HDFS remains the batch source of truth, `.joblib` remains outside MongoDB, and MongoDB serves cleaned profiles, reports and web prediction history.

- [ ] **Step 3: Verify launcher validation without starting a long-running server**

Run with an invalid model path:

```powershell
powershell -ExecutionPolicy Bypass -File scripts/run_web.ps1 -ModelPath missing.joblib
```

Expected: non-zero exit and a clear “Không tìm thấy model” message before Flask starts.

- [ ] **Step 4: Commit Task 9**

```powershell
git add scripts/run_web.ps1 README.md docs/hadoop_wsl_setup_vi.md
git commit -m "docs(web): add beginner launch workflow"
```

---

### Task 10: Full Verification, MongoDB Smoke Test and Browser QA

**Files:**
- Modify only files required by concrete verification failures.

- [ ] **Step 1: Run syntax and complete automated tests**

Run:

```powershell
.\.venv\Scripts\python.exe -m compileall -q src tests
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
git diff --check
```

Expected: compile succeeds, all old and new tests pass, and no whitespace errors are reported.

- [ ] **Step 2: Run a real local pipeline fixture**

Use a fresh run ID:

```powershell
$stamp = Get-Date -Format yyyyMMddHHmmss
$runId = "web-smoke-$stamp"
$trainingRunId = "web-train-$stamp"
powershell -ExecutionPolicy Bypass -File scripts/run_concept1.ps1 `
  -InputCsv data\WA_Fn-UseC_-Telco-Customer-Churn.csv `
  -RunId $runId `
  -TrainingRunId $trainingRunId `
  -ModelVersion web-model-v1 `
  -Mode Local
```

Expected: Modules A, B, C and D report `SUCCESS`.

- [ ] **Step 3: Import the smoke run into real MongoDB**

Run the updated importer using the smoke run paths, then query MongoDB with PyMongo. Expected collections:

```text
cleaned_customers
prediction_details
evaluation_reports
web_predictions
upload_jobs
```

The first three collections must contain smoke-run data before opening the website.

- [ ] **Step 4: Start Flask and verify APIs**

Start `scripts/run_web.ps1` in a hidden background process for QA. Verify:

- `GET /` returns 200.
- `GET /dashboard` returns 200.
- `GET /api/overview?runId=$runId` returns real counts.
- `POST /api/predict` returns 201 and creates one `web_predictions` document.
- `POST /api/upload` returns 201 and creates one `upload_jobs` document.

Stop the QA server after checks.

- [ ] **Step 5: Browser verification on desktop and mobile**

Verify at 1440px desktop and approximately 390px mobile:

- Navigation and active page state.
- Home KPI cards and risk counts.
- Dashboard charts and run selection.
- Prediction validation and success result.
- Search filters and unscored customer state.
- Upload partial success and rejected download.
- Keyboard focus visibility.
- No horizontal overflow except the intended table wrapper.
- No browser console errors.

Capture the persisted visual-companion `layout-a.html` as the accepted reference image, capture the latest desktop/mobile website screenshots, and use `view_image` on the accepted reference and latest screenshots before completion.

- [ ] **Step 6: Run final repository checks**

```powershell
git status -sb
git log --oneline -10
```

Expected: only intentional committed work remains and the feature branch is ready to push.

- [ ] **Step 7: Commit verification-only fixes if required**

If verification required code changes, stage only those files and commit:

```powershell
git commit -m "fix(web): resolve final verification issues"
```

If no files changed, do not create an empty commit.
