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

## 2. Chạy trên DFS local

```powershell
python -m src.module_a.run `
  --input data/WA_Fn-UseC_-Telco-Customer-Churn.csv `
  --output-root .runtime/runs `
  --run-id demo-a
```

Output được publish tại `.runtime/runs/demo-a/module-a`. Mapper/reducer chạy
trên local engine; map output nằm trong bounded RAM và các spill file tạm được
xóa khi job kết thúc.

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

DFS local không ghi đè `runId` đã tồn tại. Mỗi module chỉ publish các CSV,
manifest và report đã hợp nhất; không giữ các part-file tạm.
