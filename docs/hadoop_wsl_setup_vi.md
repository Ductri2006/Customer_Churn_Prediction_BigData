# Hadoop trên WSL Ubuntu

Pipeline Concept 1 chạy Hadoop-only. WSL cung cấp Hadoop 3.3.6, Java 11,
Python environment cho task và SSH localhost; không dùng `file:///` hoặc
đường chạy local để xử lý dữ liệu.

## Khởi tạo và kiểm tra

```powershell
wsl.exe -d Ubuntu -- bash scripts/hadoop/configure_single_node.sh --initialize-if-empty
wsl.exe -d Ubuntu -- bash scripts/hadoop/bootstrap_hadoop_python.sh
wsl.exe -d Ubuntu -- bash scripts/hadoop/ensure_hadoop.sh
```

`configure_single_node.sh` chỉ format namespace mới khi truyền
`--initialize-if-empty`. Các lần chạy sau không format lại NameNode.

## Chạy Concept 1

```powershell
powershell -ExecutionPolicy Bypass -File scripts/run_concept1.ps1 `
  -InputCsv data/WA_Fn-UseC_-Telco-Customer-Churn.csv `
  -RunId concept1-final-7043 `
  -TrainingRunId train-final-7043 `
  -ModelVersion churn-final-7043-v1 `
  -Distro Ubuntu
```

Wrapper tự đổi đường dẫn Windows sang `/mnt/<drive>/...`, upload input vào
HDFS và gọi các job A1–A3, B, C1–C3, D1–D4. Kết quả chỉ được publish sau
`_SUCCESS` và atomic rename:

```text
/customer-churn/runs/<RunId>/module-a
/customer-churn/runs/<RunId>/module-c
/customer-churn/runs/<RunId>/module-d
/customer-churn/models/<ModelVersion>
```

Kiểm tra cuối:

```bash
bash scripts/hadoop/verify_concept1.sh \
  --run-id concept1-final-7043 \
  --model-version churn-final-7043-v1
```

## Dùng output cho web (tùy chọn)

HDFS là source-of-truth. Nếu cần MongoDB/web, dùng
`scripts/hadoop/fetch_hdfs_path.ps1` để fetch `valid.csv`,
`prediction_detail.csv`, `final_report.json` và model từ HDFS rồi chạy
`scripts/run_web.ps1`. Việc fetch này chỉ phục vụ serving, không thay thế các
job MapReduce.
