# Dữ liệu chính thức của đồ án

`WA_Fn-UseC_-Telco-Customer-Churn.csv` là dữ liệu Telco Customer Churn được
giao cho đề tài. File có 7.043 bản ghi dữ liệu (không tính header) và là input
chính thức khi chạy Concept 1 trên DFS local.

Không dùng `tests/fixtures/telco_test.csv` cho demo hoặc báo cáo; file đó chỉ
là fixture nhỏ để kiểm thử tự động nhanh.

Lệnh demo chính thức:

```powershell
powershell -ExecutionPolicy Bypass -File scripts/run_concept1.ps1 `
  -InputCsv data/WA_Fn-UseC_-Telco-Customer-Churn.csv `
  -OutputRoot .runtime `
  -IngestId concept1-final-7043
```
