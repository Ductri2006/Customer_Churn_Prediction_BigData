# Module A - Chuẩn bị dữ liệu

Module A nhận file Telco CSV gốc và tạo ra ba kết quả có thể kiểm tra:

```text
JT-A1 Validate/Clean -> valid.csv, rejected.csv, counters
JT-A2 Train/Test Split -> train.csv, test.csv
JT-A3 Quality Report -> cleaning_report.json
```

## 1. Vì sao phải có ba job?

- **A1** kiểm tra schema 21 cột, chuẩn hóa khoảng trắng/category và giữ dòng lỗi riêng. `TotalCharges` rỗng được giữ nguyên vì Module B sẽ impute giá trị thiếu.
- **A2** dùng `SHA256(customerID) % 100`. Bucket nhỏ hơn 20 vào TEST, còn lại vào TRAIN. Vì hash không phụ thuộc thứ tự input nên chạy lại vẫn có cùng kết quả.
- **A3** kiểm tra các đẳng thức: `inputRows = validRows + invalidRows`, `validRows = trainRows + testRows`, và không có ID trùng giữa TRAIN/TEST.

## 2. Chạy local để học

```powershell
python -m src.module_a.run `
  --input tests/fixtures/telco_small.csv `
  --output-root artifacts/runs `
  --run-id demo-a
```

Sau khi chạy, đọc:

```text
artifacts/runs/demo-a/module-a/valid/valid.csv
artifacts/runs/demo-a/module-a/train/train.csv
artifacts/runs/demo-a/module-a/test/test.csv
artifacts/runs/demo-a/module-a/quality/cleaning_report.json
```

## 3. Mapper/Combiner/Partitioner/Reducer

Ví dụ một dòng hợp lệ đi qua A1:

```text
CSV row
  -> mapper: VALID + customerID
  -> combiner: giữ nguyên customer row
  -> partitioner: nhóm VALID vào reducer R0
  -> reducer: giữ row đầu tiên của customerID
```

Dòng lỗi phát ra hai record: `REJECTED` để lưu lại dữ liệu gốc và `ERROR_COUNTER` để đếm nguyên nhân. Nhờ vậy một dòng xấu không làm hỏng cả batch.

## 4. Chạy Hadoop Streaming

```powershell
powershell -ExecutionPolicy Bypass -File scripts/hadoop/run_module_a.ps1 `
  -InputCsv tests/fixtures/telco_small.csv `
  -RunId demo-a-hadoop `
  -HdfsRoot /customer-churn
```

Script tự kiểm tra Java, SSH, HDFS/YARN và Streaming JAR. Nó không format NameNode và không ghi đè `runId` đã tồn tại.

