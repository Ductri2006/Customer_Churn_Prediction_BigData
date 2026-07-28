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

Import report sau khi D4 hoàn tất:

```powershell
.\.venv\Scripts\python.exe -m src.serving.import_reports `
  --prediction-detail artifacts/concept1/runs/demo/module-c/details/prediction_detail.csv `
  --final-report artifacts/concept1/runs/demo/module-d/reports/final_report.json `
  --mongo-uri mongodb://localhost:27017 `
  --database customer_churn
```

Trong Compass, mở database `customer_churn` và hai collection `prediction_details`, `evaluation_reports`. Import dùng upsert nên chạy lại cùng `runId` không tạo bản ghi trùng.

Khởi động dashboard:

```powershell
.\.venv\Scripts\python.exe -m src.serving.app
```

Mở `http://127.0.0.1:5000`. Dashboard chỉ đọc dữ liệu MongoDB; HDFS vẫn là nguồn batch chính.
