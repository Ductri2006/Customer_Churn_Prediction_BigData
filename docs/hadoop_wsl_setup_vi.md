# Hadoop trên WSL Ubuntu

## Kiểm tra môi trường

```powershell
powershell -ExecutionPolicy Bypass -File scripts/hadoop/ensure_hadoop.ps1 -CheckOnly
```

Script dùng Hadoop 3.3.6, Java 11 và SSH localhost. Nếu daemon chưa chạy, lệnh chạy job sẽ tự khởi động NameNode, DataNode, ResourceManager và NodeManager.

Trong môi trường single-node, HDFS đôi khi giữ safe mode dù DataNode đang sống. Helper chỉ tự `leave safe mode` khi `LiveDataNodes >= 1` và `Missing blocks = 0`; helper không bao giờ format NameNode.

## Đường dẫn Windows và WSL

PowerShell wrapper tự đổi đường dẫn bằng `wslpath`. CSV được copy vào thư mục tạm ASCII trước khi `hdfs dfs -put`, tránh lỗi Java khi đường dẫn Windows có dấu tiếng Việt.

## MongoDB Compass và web dashboard

MongoDB Compass kết nối tới `mongodb://localhost:27017`. Chọn đúng workflow theo mode đã chạy; output Hadoop không tự xuất hiện tại các đường dẫn của Local mode.

### Sau khi chạy Local mode

Local mode tạo sẵn các file serving và model trên Windows:

```powershell
.\.venv\Scripts\python.exe -m src.serving.import_reports `
  --cleaned-customers artifacts\concept1\runs\demo-local-001\module-a\valid\valid.csv `
  --prediction-detail artifacts\concept1\runs\demo-local-001\module-c\details\prediction_detail.csv `
  --final-report artifacts\concept1\runs\demo-local-001\module-d\reports\final_report.json `
  --mongo-uri mongodb://localhost:27017 `
  --database customer_churn
```

Mở Compass tại `mongodb://localhost:27017`, chọn database `customer_churn`, rồi chạy launcher:

```powershell
powershell -ExecutionPolicy Bypass -File scripts/run_web.ps1 `
  -ModelPath artifacts\concept1\models\train-demo-001\churn_pipeline.joblib
```

Mở `http://127.0.0.1:5000`.

### Sau khi chạy Hadoop mode

Chạy Concept 1 Hadoop với một `RunId` cụ thể, ví dụ `demo-hadoop-001`:

```powershell
powershell -ExecutionPolicy Bypass -File scripts/run_concept1.ps1 `
  -InputCsv ..\WA_Fn-UseC_-Telco-Customer-Churn.csv `
  -RunId demo-hadoop-001 `
  -TrainingRunId train-hadoop-001 `
  -ModelVersion churn-lr-hadoop-v1 `
  -Mode Hadoop
```

Module A/C/D được publish lên HDFS. Trước khi import MongoDB, fetch Module A cleaned CSV (`valid.csv`), Module C `prediction_detail.csv` và Module D `final_report.json` về local. Model đã được train trên Windows tại `artifacts\concept1\hadoop-work\<RunId>\model\churn_pipeline.joblib`; copy model vào cùng thư mục web-input trước khi launcher:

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

Chỉ sau khi ba file và model đã có trên local mới chạy importer:

```powershell
.\.venv\Scripts\python.exe -m src.serving.import_reports `
  --cleaned-customers artifacts\concept1\hadoop-work\demo-hadoop-001\web-input\cleaned\valid.csv `
  --prediction-detail artifacts\concept1\hadoop-work\demo-hadoop-001\web-input\prediction_detail.csv `
  --final-report artifacts\concept1\hadoop-work\demo-hadoop-001\web-input\final_report.json `
  --mongo-uri mongodb://localhost:27017 `
  --database customer_churn
```

Mở Compass tại `mongodb://localhost:27017`, chọn database `customer_churn`, rồi chạy launcher với model local đã copy:

```powershell
powershell -ExecutionPolicy Bypass -File scripts/run_web.ps1 `
  -ModelPath artifacts\concept1\hadoop-work\demo-hadoop-001\web-input\model\churn_pipeline.joblib
```

Mở `http://127.0.0.1:5000`. Import dùng upsert nên chạy lại cùng `runId` không tạo bản ghi trùng.

HDFS vẫn là batch source-of-truth. MongoDB phục vụ cleaned profiles, reports và lịch sử prediction từ web; model `.joblib` luôn nằm ngoài MongoDB. Xem thêm [Beginner workflow](../README.md#beginner-workflow-concept-1---mongodb---web-dashboard).
