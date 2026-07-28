# JT-A1 Validate and Clean

## Input

CSV gốc có đúng 21 cột theo `src.common.constants.RAW_COLUMNS`.

## Luồng một dòng

```text
mapper -> VALID hoặc REJECTED + ERROR_COUNTER
combiner -> cộng counter, giữ nguyên customer row
partitioner -> VALID=R0, REJECTED=R1, ERROR_COUNTER=R2
reducer -> phát hiện customerID trùng và giữ occurrence đầu tiên
```

## Output

- `valid.csv`: dòng hợp lệ đã chuẩn hóa.
- `rejected.csv`: dòng lỗi kèm `errorReason` và `rawRecord`.
- `a1_counters.json`: số lỗi theo nguyên nhân.
- `manifest.json`: số dòng để A3 đối soát.

`TotalCharges` rỗng không phải lỗi. Giá trị này được giữ là chuỗi rỗng để pandas của Module B đọc thành missing value và impute trong pipeline huấn luyện.

