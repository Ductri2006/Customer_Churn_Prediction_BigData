# Kiến trúc phần công việc của Huy

## Ranh giới trách nhiệm

Module B sở hữu model contract. Module C sở hữu prediction contract. Module A chỉ cần bàn giao CSV sạch đúng schema; Module D chỉ đọc output đã publish của Module C.

Luồng chính:

```text
Module A TRAIN
  → B1 feature preparation
  → B2 Logistic Regression
  → B3 evaluation + threshold
  → B4 versioned artifact
  → C1 batch scoring
  → C2 classify + risk
  → C3 reconcile + publish
  → Module D
```

## Module B

`ColumnTransformer` chọn cột theo tên contract, vì vậy việc đổi thứ tự cột đầu vào không đổi feature order nội bộ. Numeric sử dụng median imputation và standardization. Categorical sử dụng most-frequent imputation và `OneHotEncoder(handle_unknown="ignore")`.

Preprocessing và classifier nằm trong cùng một fitted `Pipeline`, được ghi trực tiếp vào artifact. Module C không có code fit.

Threshold là metadata của model, không phải hằng số của Module C. Risk thresholds là quy tắc prediction contract độc lập:

- `HIGH`: probability `>= 0.70`
- `MEDIUM`: `0.40 <= probability < 0.70`
- `LOW`: probability `< 0.40`

## Module C

### JT-C1

Input schema được kiểm tra trước khi lặp qua rows. Artifact type, format, feature schema và optional expected model version cũng được kiểm tra trước. Lỗi cấp row như numeric không hợp lệ hoặc `customerID` rỗng được ghi rejected. Duplicate ID giữ occurrence đầu và reject các occurrence sau.

### JT-C2

Mỗi scored row tạo:

- một detail record;
- một `RESULT` counter;
- một `RISK` counter.

Combiner cộng local counters. Logical partition mapping là `RESULT → R0`, `RISK → R1`, `DETAIL → R2`.

### JT-C3

C3 nhận manifest của C1 và C2 theo cùng `runId`/`modelVersion`/threshold. Reducer kiểm tra ba bất biến trước khi tạo summary. Orchestrator chạy toàn bộ chuỗi trong staging directory và rename directory để publish atomically.

## Ghi chú Hadoop

Tên JT-C1…C3 là logical MapReduce jobs, không phải ba JobTracker daemon vật
lý. Mapper, combiner, partitioner và reducer được chạy trong YARN containers
qua Hadoop Streaming; postprocess chỉ đóng gói kết quả và publish atomic lên
HDFS. `ChurnPartitioner.java` ánh xạ `RESULT → R0`, `RISK → R1`,
`DETAIL → R2`; `SCORED` được hash ổn định theo `customerID`.

Entrypoint chính là `scripts/run_concept1.ps1` (Hadoop-only), hoặc các wrapper
`scripts/hadoop/run_module_a.ps1`, `run_module_bc.ps1` và `run_module_d.ps1`.
Không dùng các script publish/fetch local cũ để thay thế MapReduce.
