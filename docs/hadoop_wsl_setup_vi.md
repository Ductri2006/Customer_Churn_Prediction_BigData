# Hadoop trên WSL Ubuntu

## Kiểm tra môi trường

```powershell
powershell -ExecutionPolicy Bypass -File scripts/hadoop/ensure_hadoop.ps1 -CheckOnly
```

Script dùng Hadoop 3.3.6, Java 11 và SSH localhost. Nếu daemon chưa chạy, lệnh chạy job sẽ tự khởi động NameNode, DataNode, ResourceManager và NodeManager.

Trong môi trường single-node, HDFS đôi khi giữ safe mode dù DataNode đang sống. Helper chỉ tự `leave safe mode` khi `LiveDataNodes >= 1` và `Missing blocks = 0`; helper không bao giờ format NameNode.

## Đường dẫn Windows và WSL

PowerShell wrapper tự đổi đường dẫn bằng `wslpath`. CSV được copy vào thư mục tạm ASCII trước khi `hdfs dfs -put`, tránh lỗi Java khi đường dẫn Windows có dấu tiếng Việt.

## MongoDB Compass

MongoDB Compass kết nối tới:

```text
mongodb://localhost:27017
```

Import customers đã làm sạch, prediction và report sau khi D4 hoàn tất:

```powershell
.\.venv\Scripts\python.exe -m src.serving.import_reports `
  --cleaned-customers artifacts\concept1\runs\demo-local-001\module-a\valid\valid.csv `
  --prediction-detail artifacts\concept1\runs\demo-local-001\module-c\details\prediction_detail.csv `
  --final-report artifacts\concept1\runs\demo-local-001\module-d\reports\final_report.json `
  --mongo-uri mongodb://localhost:27017 `
  --database customer_churn
```

Trong Compass, mở database `customer_churn` và các collection `cleaned_customers`, `prediction_details`, `evaluation_reports`. Import dùng upsert nên chạy lại cùng `runId` không tạo bản ghi trùng.

Khởi động dashboard:

```powershell
powershell -ExecutionPolicy Bypass -File scripts/run_web.ps1 `
  -ModelPath artifacts\concept1\models\train-demo-001\churn_pipeline.joblib
```

Mở `http://127.0.0.1:5000`. HDFS vẫn là nguồn batch chính; model `.joblib` nằm ngoài MongoDB. MongoDB phục vụ profiles đã làm sạch, reports và lịch sử prediction từ web.

Xem quy trình đầy đủ từ Concept 1 đến MongoDB Compass và web dashboard trong [Beginner workflow](../README.md#beginner-workflow-concept-1---mongodb---web-dashboard).
