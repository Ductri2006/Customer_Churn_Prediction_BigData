# Customer Churn Prediction — phần của Huy

Repository này triển khai lại sạch **Module B — Model Training** và **Module C — Batch Churn Prediction** theo Concept 1 HDFS + MapReduce.

![Luồng Module B và Module C](docs/diagrams/huy-module-b-c-workflow.svg)

## Phạm vi đã hoàn thành

### Module B — Training Tasks B1–B4

1. **B1 Feature Preparation:** kiểm tra schema TRAIN, tách `customerID`/`Churn`, impute numeric, impute và one-hot categorical.
2. **B2 Model Training:** fit một scikit-learn `Pipeline` chứa preprocessing và `LogisticRegression`; validation tách có stratify và không fit bằng dữ liệu validation/test.
3. **B3 Evaluation & Threshold:** tính confusion matrix, accuracy, precision, recall, F1; threshold mặc định được chọn trên validation để tối đa F1.
4. **B4 Package & Version:** sinh `churn_pipeline.joblib`, `model_manifest.json`, `metrics.json` với `modelVersion`, `trainingRunId`, schema, threshold, thời gian, config và phiên bản thư viện.

Module B không được mô tả như Hadoop MapReduce vì code thực tế là scikit-learn.

### Module C — Logical Jobs C1–C3

- **JT-C1 Batch Scoring:** load artifact đúng một lần/process, fail-fast khi model/schema sai, xử lý từng dòng, `predict_proba`, dedupe `customerID`, đưa dòng lỗi sang rejected.
- **JT-C2 Classify & Risk:** đọc threshold từ artifact, tạo `CHURN/STAY`, gán `HIGH/MEDIUM/LOW`, tổng hợp counters và ghi prediction detail.
- **JT-C3 Run Summary & Publish:** đối soát counters, tạo `prediction_summary.json`, chỉ publish cả run sau khi tất cả job thành công.

Mỗi logical job có `driver.py`, `mapper.py`, `partitioner.py`, `reducer.py`; C1/C2 có `combiner.py` cho local counters. Code hiện cung cấp local runner có cùng contract dữ liệu để chạy và kiểm thử không cần cụm Hadoop. Khi triển khai Hadoop Streaming, các stage này là lõi logic để bọc stdin/stdout, còn HDFS là nơi fetch/publish.

## Cấu trúc chính

```text
config/training.json
docs/
  architecture.md
  contracts/
  diagrams/
src/
  common/
  module_b/training/
  module_c/jobs/
    jt_c1_batch_scoring/
    jt_c2_classify_risk/
    jt_c3_run_summary/
tests/
  fixtures/
  unit/
  integration/
```

## Cài đặt

Yêu cầu Python 3.10 trở lên.

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
```

Có thể cài package editable để dùng hai command ngắn:

```powershell
python -m pip install -e .
```

## Chạy Module B

```powershell
python -m src.module_b.training.train `
  --input tests/fixtures/telco_small.csv `
  --output-dir artifacts/model-v1 `
  --training-run-id train-demo-001 `
  --model-version churn-lr-v1 `
  --config config/training.json
```

Kết quả:

```text
artifacts/model-v1/
  churn_pipeline.joblib
  model_manifest.json
  metrics.json
```

Không truyền `--model-version` thì Module B tự sinh version từ UTC timestamp và hash của training run/code version.

## Chạy Module C

```powershell
python -m src.module_c.run `
  --input tests/fixtures/telco_small.csv `
  --model artifacts/model-v1/churn_pipeline.joblib `
  --output-root runs `
  --run-id batch-demo-001 `
  --expected-model-version churn-lr-v1
```

Kết quả được publish atomically:

```text
runs/batch-demo-001/module-c/
  _SUCCESS
  stage/scored/
    scored_detail.csv
    prediction_rejected.csv
    manifest.json
    _SUCCESS
  details/
    prediction_detail.csv
    classification_counts.json
    risk_summary.json
    manifest.json
    _SUCCESS
  summary/
    prediction_summary.json
    classification_counts.json
    risk_summary.json
    manifest.json
    _SUCCESS
  rejected/
    prediction_rejected.csv
```

Nếu một run cùng `runId` đã tồn tại, chương trình không ghi đè. Nếu C1/C2/C3 lỗi, staging directory bị dọn và không có output dở dang được publish.

## Chạy riêng từng logical job

```powershell
python -m src.module_c.jobs.jt_c1_batch_scoring.driver --help
python -m src.module_c.jobs.jt_c2_classify_risk.driver --help
python -m src.module_c.jobs.jt_c3_run_summary.driver --help
```

## Kiểm thử

```powershell
python -m unittest discover -s tests -v
```

Các test bao phủ:

- feature order được khóa theo contract;
- category mới không làm inference lỗi;
- numeric thiếu được impute;
- artifact/model version và schema được kiểm tra;
- boundary threshold và risk;
- batch có/không có `actual`;
- bad row đi rejected;
- các tổng `input = scored + rejected`, `scored = CHURN + STAY`, `scored = HIGH + MEDIUM + LOW`.

## Contracts và sơ đồ

- [Model contract](docs/contracts/model_contract.md)
- [Prediction contract](docs/contracts/prediction_contract.md)
- [Architecture](docs/architecture.md)
- [Sơ đồ SVG](docs/diagrams/huy-module-b-c-workflow.svg)
- [Nguồn Mermaid](docs/diagrams/huy-module-b-c-workflow.mmd)
- [Module B draw.io](docs/diagrams/03_module_b_model_training.drawio)
- [Module C draw.io](docs/diagrams/04_module_c_batch_prediction.drawio)
