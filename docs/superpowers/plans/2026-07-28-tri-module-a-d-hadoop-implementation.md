# Module A and D Hadoop Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Implement Trí's Module A and Module D as beginner-friendly local and Hadoop Streaming pipelines, with automatic WSL Hadoop startup, MongoDB serving, and complete automated verification.

**Architecture:** Keep business logic in small pure-Python mapper/combiner/partitioner/reducer modules. Local drivers call those functions for fast tests; Hadoop Streaming entrypoints adapt the same logic to tab-separated JSON records on `stdin/stdout`. A PowerShell/WSL orchestrator runs A1-A3, Huy's B/C, D1-D4, and optional MongoDB import without overwriting an existing `runId`.

**Tech Stack:** Python 3.10+, `unittest`, pandas/scikit-learn from the existing project, Hadoop 3.3.6 Streaming, WSL Ubuntu 22.04, Flask, PyMongo, MongoDB.

---

## Task 1: Project Contracts and Environment Helpers

**Files:**
- Create: `src/module_a/__init__.py`
- Create: `src/module_a/jobs/__init__.py`
- Create: `src/module_d/__init__.py`
- Create: `src/module_d/jobs/__init__.py`
- Create: `src/common/data_contracts.py`
- Create: `config/pipeline.json`
- Create: `scripts/hadoop/ensure_hadoop.sh`
- Create: `scripts/hadoop/ensure_hadoop.ps1`
- Modify: `src/common/constants.py`
- Modify: `.gitignore`
- Test: `tests/unit/test_data_contracts.py`

- [ ] **Step 1: Write failing contract tests**

```python
def test_full_telco_schema_is_required():
    require_raw_columns(RAW_COLUMNS)

def test_total_charges_blank_is_missing_not_a_rejected_schema_error():
    row = normalize_raw_row({**valid_row(), "TotalCharges": ""}, row_number=2)
    self.assertEqual(row["TotalCharges"], "")

def test_unknown_churn_value_is_rejected_with_reason():
    with self.assertRaises(RowValidationError) as context:
        normalize_raw_row({**valid_row(), "Churn": "MAYBE"}, row_number=2)
    self.assertIn("Churn", str(context.exception))
```

- [ ] **Step 2: Run the focused test and verify RED**

Run: `python -m unittest tests.unit.test_data_contracts -v`

Expected: FAIL because `src.common.data_contracts` does not exist yet.

- [ ] **Step 3: Implement the smallest contract layer**

Add ordered raw columns, accepted categorical values, numeric conversion helpers, a `RowValidationError` carrying `row_number` and `reason`, and `normalize_raw_row`. Keep empty `TotalCharges` as `""`; reject malformed non-empty numbers. Add Vietnamese docstrings explaining why missing numeric values are preserved for Module B's imputer.

- [ ] **Step 4: Run the focused test and verify GREEN**

Run: `python -m unittest tests.unit.test_data_contracts -v`

Expected: all contract tests pass.

- [ ] **Step 5: Add Hadoop environment checks**

`ensure_hadoop.sh` must set `JAVA_HOME=/usr/lib/jvm/java-11-openjdk-amd64` and `HADOOP_HOME=/home/ductr/hadoop-3.3.6` when unset, verify the streaming JAR and localhost SSH, start only missing DFS/YARN daemons, wait for safe mode, and never run `hdfs namenode -format`. `ensure_hadoop.ps1` invokes the WSL script and forwards errors.

- [ ] **Step 6: Add config and ignore generated data**

`config/pipeline.json` contains HDFS root, Hadoop streaming JAR, split percentage, risk thresholds, and MongoDB URI. Add `data/`, `artifacts/`, `runs/`, `hadoop_tmp/`, and `.venv/` to `.gitignore`. Do not copy the 7,043-row CSV into Git history.

## Task 2: Module A Core JT-A1 Validate and Clean

**Files:**
- Create: `src/module_a/jobs/jt_a1_validate_clean/mapper.py`
- Create: `src/module_a/jobs/jt_a1_validate_clean/combiner.py`
- Create: `src/module_a/jobs/jt_a1_validate_clean/partitioner.py`
- Create: `src/module_a/jobs/jt_a1_validate_clean/reducer.py`
- Create: `src/module_a/jobs/jt_a1_validate_clean/driver.py`
- Test: `tests/unit/test_module_a_a1.py`

- [ ] **Step 1: Write failing A1 tests**

Cover: valid row normalization; blank `TotalCharges`; malformed numeric rejection; missing column failure before processing; invalid category rejection; duplicate customer ID keeps the first row and rejects later rows; counters satisfy `inputRows = validRows + invalidRows`.

```python
def test_duplicate_customer_id_is_rejected_after_the_first_occurrence():
    result = reduce_valid_records([valid_record("c-1"), valid_record("c-1")])
    self.assertEqual(len(result.valid), 1)
    self.assertEqual(result.rejected[0]["errorReason"], "duplicate customerID")
```

- [ ] **Step 2: Run A1 tests and verify RED**

Run: `python -m unittest tests.unit.test_module_a_a1 -v`

Expected: FAIL because the A1 package does not exist.

- [ ] **Step 3: Implement A1 stage functions**

Mapper emits typed records `VALID`, `REJECTED`, and `ERROR_COUNTER`. Combiner only sums error counters and passes row records unchanged. Partitioner returns logical groups `R0`, `R1`, and `R2` for local execution. Reducer groups valid rows by `customerID`, performs duplicate detection, and produces a manifest-ready result. The driver reads CSV safely with `csv.DictReader`, writes `valid.csv`, `rejected.csv`, `a1_counters.json`, `manifest.json`, and `_SUCCESS` atomically.

- [ ] **Step 4: Run A1 tests and verify GREEN**

Run: `python -m unittest tests.unit.test_module_a_a1 -v`

Expected: all A1 tests pass.

- [ ] **Step 5: Add Vietnamese learning documentation**

Create `src/module_a/jobs/jt_a1_validate_clean/README.md` showing one input row, the mapper decision, emitted key/value, reducer output, and common errors.

## Task 3: Module A Core JT-A2 and JT-A3

**Files:**
- Create: `src/module_a/jobs/jt_a2_train_test_split/mapper.py`
- Create: `src/module_a/jobs/jt_a2_train_test_split/partitioner.py`
- Create: `src/module_a/jobs/jt_a2_train_test_split/reducer.py`
- Create: `src/module_a/jobs/jt_a2_train_test_split/driver.py`
- Create: `src/module_a/jobs/jt_a3_quality_report/mapper.py`
- Create: `src/module_a/jobs/jt_a3_quality_report/combiner.py`
- Create: `src/module_a/jobs/jt_a3_quality_report/partitioner.py`
- Create: `src/module_a/jobs/jt_a3_quality_report/reducer.py`
- Create: `src/module_a/jobs/jt_a3_quality_report/driver.py`
- Test: `tests/unit/test_module_a_a2_a3.py`

- [ ] **Step 1: Write failing split/report tests**

Test SHA256 split determinism independent of input order, boundary rule `< 20 => TEST`, no duplicate ID in both outputs, counter reconciliation, reject-rate calculation, and stable quality-report ordering.

- [ ] **Step 2: Run tests and verify RED**

Run: `python -m unittest tests.unit.test_module_a_a2_a3 -v`

Expected: FAIL because A2/A3 packages do not exist.

- [ ] **Step 3: Implement A2**

Use `int(hashlib.sha256(customer_id.encode("utf-8")).hexdigest(), 16) % 100`. Keep the split function pure and documented. Driver reads `valid.csv`, writes `train.csv`, `test.csv`, `split_manifest.json`, `manifest.json`, and `_SUCCESS`.

- [ ] **Step 4: Implement A3**

Read A1/A2 manifests, map metrics to `QUALITY` records, combine local counts, reduce into one JSON report, validate `inputRows`, `validRows`, `invalidRows`, `trainRows`, and `testRows`, and write `_SUCCESS` only after all files are complete.

- [ ] **Step 5: Run tests and verify GREEN**

Run: `python -m unittest tests.unit.test_module_a_a2_a3 -v`

Expected: all A2/A3 tests pass.

- [ ] **Step 6: Add local Module A orchestrator**

Create `src/module_a/run.py` with `run_module_a(input_csv, output_root, run_id)` and a CLI. It creates a staging directory, runs A1/A2/A3, validates all manifests, then atomically publishes `runs/<runId>/module-a`.

## Task 4: Hadoop Streaming Adapter for Module A

**Files:**
- Create: `src/common/streaming_protocol.py`
- Create: `src/module_a/streaming.py`
- Create: `scripts/hadoop/run_module_a.sh`
- Create: `scripts/hadoop/run_module_a.ps1`
- Test: `tests/unit/test_streaming_protocol.py`
- Test: `tests/integration/test_module_a_local.py`

- [ ] **Step 1: Write failing protocol tests**

Test JSON-line encode/decode, rejection of malformed lines, no logging on stdout, and round-tripping Unicode category values.

- [ ] **Step 2: Run tests and verify RED**

Run: `python -m unittest tests.unit.test_streaming_protocol -v`

Expected: FAIL because the protocol module does not exist.

- [ ] **Step 3: Implement protocol and streaming entrypoints**

The protocol writes `<key>\t<json>`. Streaming mapper/combiner/reducer entrypoints call the same A1/A2/A3 core functions and write only machine-readable records to stdout. `run_module_a.sh` copies source files to an ASCII temporary directory, uploads RAW CSV, submits A1, routes tagged stage output to final HDFS files, submits A2, submits A3, and writes a run manifest. It validates paths and refuses an existing `runId`.

- [ ] **Step 4: Run local integration tests and verify GREEN**

Run: `python -m unittest tests.integration.test_module_a_local -v`

Expected: local A1-A3 output exists, has `_SUCCESS`, and matches the full CSV counters.

- [ ] **Step 5: Add an opt-in Hadoop integration test**

Create `tests/integration/test_module_a_hadoop.py` that skips with a clear message when `RUN_HADOOP_TESTS != 1`. When enabled, it calls the WSL script on the 41-row fixture and verifies HDFS outputs and reconciliation.

## Task 5: Module D Core JT-D1 and JT-D2

**Files:**
- Create: `src/module_d/jobs/jt_d1_evaluation/mapper.py`
- Create: `src/module_d/jobs/jt_d1_evaluation/combiner.py`
- Create: `src/module_d/jobs/jt_d1_evaluation/partitioner.py`
- Create: `src/module_d/jobs/jt_d1_evaluation/reducer.py`
- Create: `src/module_d/jobs/jt_d1_evaluation/driver.py`
- Create: `src/module_d/jobs/jt_d2_service_statistics/mapper.py`
- Create: `src/module_d/jobs/jt_d2_service_statistics/combiner.py`
- Create: `src/module_d/jobs/jt_d2_service_statistics/partitioner.py`
- Create: `src/module_d/jobs/jt_d2_service_statistics/reducer.py`
- Create: `src/module_d/jobs/jt_d2_service_statistics/driver.py`
- Test: `tests/unit/test_module_d_d1_d2.py`

- [ ] **Step 1: Write failing D1/D2 tests**

Cover TP/FP/TN/FN, inclusive metrics, zero-division safety, no-actual `N/A`, service dimensions, deterministic sort, and churn-rate values.

- [ ] **Step 2: Run tests and verify RED**

Run: `python -m unittest tests.unit.test_module_d_d1_d2 -v`

Expected: FAIL because D1/D2 packages do not exist.

- [ ] **Step 3: Implement D1 and D2**

Use the published Module C prediction contract as the only input schema. D1 uses `prediction` for the predicted class and nullable `actual` for evaluation. D2 uses `prediction == "CHURN"` for churn counts. Keep all aggregation functions pure and explain each key in Vietnamese docstrings.

- [ ] **Step 4: Run tests and verify GREEN**

Run: `python -m unittest tests.unit.test_module_d_d1_d2 -v`

Expected: all D1/D2 tests pass.

## Task 6: Module D Core JT-D3 and JT-D4

**Files:**
- Create: `src/module_d/jobs/jt_d3_segment_statistics/mapper.py`
- Create: `src/module_d/jobs/jt_d3_segment_statistics/combiner.py`
- Create: `src/module_d/jobs/jt_d3_segment_statistics/partitioner.py`
- Create: `src/module_d/jobs/jt_d3_segment_statistics/reducer.py`
- Create: `src/module_d/jobs/jt_d3_segment_statistics/driver.py`
- Create: `src/module_d/jobs/jt_d4_final_report/mapper.py`
- Create: `src/module_d/jobs/jt_d4_final_report/partitioner.py`
- Create: `src/module_d/jobs/jt_d4_final_report/reducer.py`
- Create: `src/module_d/jobs/jt_d4_final_report/driver.py`
- Create: `src/module_d/run.py`
- Test: `tests/unit/test_module_d_d3_d4.py`

- [ ] **Step 1: Write failing D3/D4 tests**

Test tenure boundaries `0`, `12`, `13`, `24`, `25`, `48`, `49`; risk aggregation; missing required report detection; mismatched run/model rejection; final report manifest completeness.

- [ ] **Step 2: Run tests and verify RED**

Run: `python -m unittest tests.unit.test_module_d_d3_d4 -v`

Expected: FAIL because D3/D4 packages do not exist.

- [ ] **Step 3: Implement D3**

Use `0-12`, `13-24`, `25-48`, and `49+` buckets. Emit one total/churn record for tenure and one for risk level. Reducer returns stable JSON arrays.

- [ ] **Step 4: Implement D4 and local orchestrator**

D4 reads D1/D2/D3 outputs, checks the same `runId` and `modelVersion`, joins all reports, records source paths and job statuses, and writes final reports atomically. `run_module_d` submits D1-D3 concurrently with `concurrent.futures`, waits for all results, then invokes D4.

- [ ] **Step 5: Run tests and verify GREEN**

Run: `python -m unittest tests.unit.test_module_d_d3_d4 -v`

Expected: all D3/D4 tests pass.

## Task 7: Hadoop Streaming Adapter for Module D

**Files:**
- Create: `src/module_d/streaming.py`
- Create: `scripts/hadoop/run_module_d.sh`
- Create: `scripts/hadoop/run_module_d.ps1`
- Test: `tests/integration/test_module_d_local.py`
- Test: `tests/integration/test_module_d_hadoop.py`

- [ ] **Step 1: Write failing D streaming integration test**

Create a small prediction-detail fixture and assert that local and Hadoop-mode outputs contain the same confusion counts, service totals, segment totals, and run/model metadata.

- [ ] **Step 2: Run the test and verify RED**

Run: `python -m unittest tests.integration.test_module_d_local -v`

Expected: FAIL because D streaming/orchestration modules do not exist.

- [ ] **Step 3: Implement streaming adapters and script**

`run_module_d.sh` submits D1, D2, and D3 with separate output directories in parallel, checks every command and `_SUCCESS`, then submits D4. It never starts D4 early. `run_module_d.ps1` converts Windows repository paths to WSL paths and forwards `runId`, input HDFS path, and output HDFS root.

- [ ] **Step 4: Run local integration test and verify GREEN**

Run: `python -m unittest tests.integration.test_module_d_local -v`

Expected: local output is complete and counters reconcile.

- [ ] **Step 5: Run Hadoop integration test when enabled**

Run: `$env:RUN_HADOOP_TESTS='1'; python -m unittest tests.integration.test_module_d_hadoop -v`

Expected: D1-D3 complete in parallel and D4 joins only after all three succeed.

## Task 8: End-to-End Hadoop Orchestrator and Huy Integration

**Files:**
- Create: `scripts/run_concept1.ps1`
- Create: `scripts/run_concept1_wsl.sh`
- Create: `scripts/hadoop/publish_local_to_hdfs.sh`
- Create: `scripts/hadoop/fetch_hdfs_to_local.sh`
- Modify: `scripts/hdfs/fetch_huy_inputs.ps1`
- Modify: `scripts/hdfs/publish_huy_outputs.ps1`
- Modify: `README.md`
- Test: `tests/integration/test_full_pipeline_local.py`

- [ ] **Step 1: Write failing full-pipeline test**

Assert one command can create Module A output, run Huy B/C on the A2 TEST input, publish C detail, run D1-D4, and reconcile `inputRows`, `validRows`, `trainRows`, `testRows`, `scoredRows`, and report totals.

- [ ] **Step 2: Run the test and verify RED**

Run: `python -m unittest tests.integration.test_full_pipeline_local -v`

Expected: FAIL because the A/D orchestrators do not exist.

- [ ] **Step 3: Implement local end-to-end orchestration**

The local command uses the repository fixture by default and accepts the full CSV path, `runId`, `trainingRunId`, `modelVersion`, and output root. It runs A, feeds A2 TRAIN into Huy B, feeds A2 TEST into Huy C, then runs D. It validates no output directory is silently overwritten.

- [ ] **Step 4: Implement WSL/Hadoop orchestration**

The WSL path starts Hadoop, uploads RAW, runs A1-A3 and D1-D4. The PowerShell wrapper runs Huy B/C using local Python and uses `hdfs dfs -get/-put` through WSL for the boundaries. All paths are converted with `wslpath`; no shell command interpolates an unvalidated run ID.

- [ ] **Step 5: Run full local integration and verify GREEN**

Run: `python -m unittest tests.integration.test_full_pipeline_local -v`

Expected: one complete local Concept 1 run with no partial publish.

- [ ] **Step 6: Add and run full Hadoop smoke test**

Run: `powershell -ExecutionPolicy Bypass -File scripts/run_concept1.ps1 -InputCsv ..\\WA_Fn-UseC_-Telco-Customer-Churn.csv -RunId demo-hadoop-001 -TrainingRunId train-hadoop-001 -ModelVersion churn-lr-hadoop-v1`

Expected: HDFS `_SUCCESS` markers for A and D, model/prediction contracts intact, and a final report for all valid predictions.

## Task 9: MongoDB Serving and Beginner API

**Files:**
- Create: `src/serving/__init__.py`
- Create: `src/serving/mongo_repository.py`
- Create: `src/serving/import_reports.py`
- Create: `src/serving/app.py`
- Create: `src/serving/templates/index.html`
- Create: `src/serving/static/style.css`
- Create: `docker-compose.mongo.yml`
- Modify: `requirements.txt`
- Modify: `pyproject.toml`
- Test: `tests/unit/test_serving_documents.py`
- Test: `tests/integration/test_serving_api.py`

- [ ] **Step 1: Write failing serving tests**

Test idempotent document keys, filter parameters, JSON summary response, customer search, and CSV export headers. Tests use an in-memory repository implementation so unit tests do not require MongoDB.

- [ ] **Step 2: Run tests and verify RED**

Run: `python -m unittest tests.unit.test_serving_documents tests.integration.test_serving_api -v`

Expected: FAIL because `src.serving` does not exist.

- [ ] **Step 3: Implement repository and importer**

Define a small repository interface, a PyMongo implementation, and a deterministic report-to-document mapper. Use upsert keys `(runId, customerID)` for details and `runId` for reports/job runs. Import errors must not delete HDFS reports.

- [ ] **Step 4: Implement Flask API/dashboard**

Add `/api/runs`, `/api/runs/<run_id>/summary`, `/api/runs/<run_id>/customers`, `/api/runs/<run_id>/customers.csv`, and a simple Vietnamese dashboard. The dashboard reads API data and displays KPI, churn/risk distribution, service stats, and a searchable table.

- [ ] **Step 5: Run serving tests and verify GREEN**

Run: `python -m unittest tests.unit.test_serving_documents tests.integration.test_serving_api -v`

Expected: all serving tests pass without MongoDB.

- [ ] **Step 6: Add optional MongoDB smoke command**

Run: `docker compose -f docker-compose.mongo.yml up -d`; then import one final report and query `/api/runs`. If Docker/MongoDB is unavailable, report the exact missing dependency while leaving HDFS output valid.

## Task 10: Documentation, Test Environment and Final Verification

**Files:**
- Modify: `README.md`
- Create: `docs/module_a_guide_vi.md`
- Create: `docs/module_d_guide_vi.md`
- Create: `docs/hadoop_wsl_setup_vi.md`
- Create: `tests/fixtures/prediction_detail_small.csv`
- Create: `tests/fixtures/raw_bad_rows.csv`

- [ ] **Step 1: Add environment setup instructions**

Document Windows/WSL path conversion, `python -m venv`, dependency installation, Hadoop daemon checks, MongoDB option, and the exact one-command demo.

- [ ] **Step 2: Run syntax and static checks**

Run: `python -m compileall src tests`

Expected: no syntax errors.

- [ ] **Step 3: Run all unit and local integration tests**

Run: `python -m unittest discover -s tests -v`

Expected: all tests pass; Hadoop tests skip only when `RUN_HADOOP_TESTS` is unset.

- [ ] **Step 4: Run full Hadoop verification**

Run: `$env:RUN_HADOOP_TESTS='1'; python -m unittest discover -s tests -v` and the full CSV PowerShell command from Task 8.

Expected: all tests pass, A/D HDFS outputs exist, and counters reconcile.

- [ ] **Step 5: Inspect generated reports manually**

Read `cleaning_report.json`, `split_manifest.json`, `evaluation_report.json`, `statistics_report.json`, and `report_manifest.json`; verify `runId`, `modelVersion`, and source paths are present.

- [ ] **Step 6: Run final diff and status checks**

Run: `git diff --check`, `git status --short`, and `git log --oneline -5`.

Expected: no whitespace errors, no generated data/model artifacts staged, and only source/docs/tests/scripts are tracked.
