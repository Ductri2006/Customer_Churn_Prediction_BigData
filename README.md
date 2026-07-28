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

## Module A va Module D cua Tri

Phan cua Tri da duoc noi vao Concept 1:

- **Module A:** JT-A1 Validate/Clean, JT-A2 deterministic TRAIN/TEST, JT-A3 Quality Report.
- **Module D:** JT-D1 Evaluation, JT-D2 Service Statistics, JT-D3 Segment Statistics, JT-D4 Final Report.
- A va D co local runner de hoc nhanh va Hadoop Streaming adapter de chay that tren HDFS/YARN.
- Module B/C cua Huy van dung scikit-learn/local batch theo contract; `src/concept1.py` noi A -> B -> C -> D.

### Chay mot lenh local

```powershell
powershell -ExecutionPolicy Bypass -File scripts/run_concept1.ps1 `
  -InputCsv tests/fixtures/telco_small.csv `
  -RunId demo-local-001 `
  -TrainingRunId train-demo-001 `
  -ModelVersion churn-lr-demo-v1 `
  -Mode Local
```

### Chay Hadoop A/D

```powershell
powershell -ExecutionPolicy Bypass -File scripts/run_concept1.ps1 `
  -InputCsv ..\WA_Fn-UseC_-Telco-Customer-Churn.csv `
  -RunId demo-hadoop-001 `
  -TrainingRunId train-hadoop-001 `
  -ModelVersion churn-lr-hadoop-v1 `
  -Mode Hadoop
```

`Mode Hadoop` tu khoi dong/check Hadoop, chay A1-A3 tren HDFS/YARN, fetch TRAIN/TEST ve local de Huy train/score, publish Module C tro lai HDFS, sau do chay D1-D4 song song D1-D3. Khong format NameNode va khong ghi de runId cu.

### Beginner workflow: Concept 1 -> MongoDB -> web dashboard

Chay tu thu muc repository. Chon mot trong hai nhanh ben duoi; khong dung cac duong dan local cua nhanh Local cho du lieu Hadoop.

#### Nhanh Local (duong dan tao boi `-Mode Local`)

1. Chay Concept 1 local:

   ```powershell
   powershell -ExecutionPolicy Bypass -File scripts/run_concept1.ps1 `
     -InputCsv tests/fixtures/telco_small.csv `
     -RunId demo-local-001 `
     -TrainingRunId train-demo-001 `
     -ModelVersion churn-lr-demo-v1 `
     -Mode Local
   ```

2. Import cleaned customers, predictions va report:

   ```powershell
   .\.venv\Scripts\python.exe -m src.serving.import_reports `
     --cleaned-customers artifacts\concept1\runs\demo-local-001\module-a\valid\valid.csv `
     --prediction-detail artifacts\concept1\runs\demo-local-001\module-c\details\prediction_detail.csv `
     --final-report artifacts\concept1\runs\demo-local-001\module-d\reports\final_report.json `
     --mongo-uri mongodb://localhost:27017 `
     --database customer_churn
   ```

3. Mo MongoDB Compass tai `mongodb://localhost:27017` va chon database `customer_churn`.

4. Chay web dashboard:

   ```powershell
   powershell -ExecutionPolicy Bypass -File scripts/run_web.ps1 `
     -ModelPath artifacts\concept1\models\train-demo-001\churn_pipeline.joblib
   ```

   Launcher chap nhan `Port` tu 1 den 65535, `UploadMaxMb` tu 1 den 1024 va `UploadMaxRows` tu 1 den 1000000; co the truyen them `-MongoUri` va `-Database` khi can.

5. Mo `http://127.0.0.1:5000`.

#### Nhanh Hadoop (phai fetch/copy output ve local truoc khi import/web)

1. Chay Concept 1 Hadoop (vi du dung `RunId demo-hadoop-001`):

   ```powershell
   powershell -ExecutionPolicy Bypass -File scripts/run_concept1.ps1 `
     -InputCsv ..\WA_Fn-UseC_-Telco-Customer-Churn.csv `
     -RunId demo-hadoop-001 `
     -TrainingRunId train-hadoop-001 `
     -ModelVersion churn-lr-hadoop-v1 `
     -Mode Hadoop
   ```

2. Sau khi Hadoop A/D va Huy B/C hoan tat, fetch Module A cleaned CSV (`valid.csv`), Module C `prediction_detail.csv` va Module D `final_report.json` tu HDFS vao local. Model `.joblib` da duoc tao local tai `artifacts\concept1\hadoop-work\<RunId>\model\churn_pipeline.joblib`; copy no vao cung thu muc web-input truoc khi launcher, khong import `.joblib` vao MongoDB:

   ```powershell
   $hadoopRunId = "demo-hadoop-001"
   $hadoopLocalRoot = "artifacts\concept1\hadoop-work\$hadoopRunId\web-input"
   powershell -ExecutionPolicy Bypass -File scripts/hadoop/fetch_hdfs_path.ps1 `
     -HdfsPath "/customer-churn/runs/$hadoopRunId/module-a/valid/valid.csv" `
     -LocalPath "$hadoopLocalRoot\cleaned\valid.csv"
   powershell -ExecutionPolicy Bypass -File scripts/hadoop/fetch_hdfs_path.ps1 `
     -HdfsPath "/customer-churn/runs/$hadoopRunId/module-c/details/prediction_detail.csv" `
     -LocalPath "$hadoopLocalRoot\prediction_detail.csv"
   powershell -ExecutionPolicy Bypass -File scripts/hadoop/fetch_hdfs_path.ps1 `
     -HdfsPath "/customer-churn/runs/$hadoopRunId/module-d/reports/final_report.json" `
     -LocalPath "$hadoopLocalRoot\final_report.json"
   New-Item -ItemType Directory -Force "$hadoopLocalRoot\model" | Out-Null
   Copy-Item "artifacts\concept1\hadoop-work\$hadoopRunId\model\churn_pipeline.joblib" `
     "$hadoopLocalRoot\model\churn_pipeline.joblib"
   ```

3. Import cac file local vua fetch vao MongoDB:

   ```powershell
   .\.venv\Scripts\python.exe -m src.serving.import_reports `
     --cleaned-customers artifacts\concept1\hadoop-work\demo-hadoop-001\web-input\cleaned\valid.csv `
     --prediction-detail artifacts\concept1\hadoop-work\demo-hadoop-001\web-input\prediction_detail.csv `
     --final-report artifacts\concept1\hadoop-work\demo-hadoop-001\web-input\final_report.json `
     --mongo-uri mongodb://localhost:27017 `
     --database customer_churn
   ```

4. Mo MongoDB Compass tai `mongodb://localhost:27017` va chon database `customer_churn`; sau do chay launcher voi model local:

   ```powershell
   powershell -ExecutionPolicy Bypass -File scripts/run_web.ps1 `
     -ModelPath artifacts\concept1\hadoop-work\demo-hadoop-001\web-input\model\churn_pipeline.joblib
   ```

5. Mo `http://127.0.0.1:5000`. HDFS van la nguon batch source-of-truth; MongoDB phuc vu cleaned profiles, reports va lich su prediction tu web, con `.joblib` nam ngoai MongoDB.

Tai lieu huong dan chi tiet:

- [Module A guide](docs/module_a_guide_vi.md)
- [Module D guide](docs/module_d_guide_vi.md)
- [Hadoop WSL + MongoDB Compass](docs/hadoop_wsl_setup_vi.md)
