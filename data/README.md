# Dữ liệu chính thức của đồ án

`WA_Fn-UseC_-Telco-Customer-Churn.csv` là dữ liệu Telco Customer Churn được
giao cho đề tài. File có 7.043 bản ghi dữ liệu (không tính header) và là input
duy nhất dùng khi chạy Concept 1 trên HDFS/YARN.

Không dùng `tests/fixtures/telco_test.csv` cho demo hoặc báo cáo; file đó chỉ
là fixture nhỏ để kiểm thử tự động nhanh.

Lệnh demo chính thức:

```powershell
powershell -ExecutionPolicy Bypass -File scripts/run_concept1.ps1 `
  -InputCsv data/WA_Fn-UseC_-Telco-Customer-Churn.csv `
  -RunId concept1-final-7043 `
  -TrainingRunId train-final-7043 `
  -ModelVersion churn-final-7043-v1 `
  -Distro Ubuntu
```
