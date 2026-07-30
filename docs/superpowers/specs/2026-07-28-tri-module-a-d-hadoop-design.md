# Thiết kế Module A và Module D trên Hadoop Streaming

## 1. Mục tiêu

Triển khai phần công việc của Trí theo Concept 1 HDFS + MapReduce, gồm:

- Module A - Data Preparation với ba logical jobs `JT-A1`, `JT-A2`, `JT-A3`.
- Module D - Statistics & Reporting với bốn logical jobs `JT-D1` đến `JT-D4`.
- Tích hợp trực tiếp với Module B và Module C hiện có của Huy.
- Tự kiểm tra và khởi động Hadoop 3.3.6 trong WSL Ubuntu 22.04.
- Publish dữ liệu báo cáo sang MongoDB và cung cấp API/dashboard cơ bản.
- Có local runner dùng chung logic để học, debug và chạy unit test nhanh.
- Có kiểm thử Hadoop Streaming thật trên HDFS/YARN trước khi bàn giao.

Nguồn dữ liệu chính là `WA_Fn-UseC_-Telco-Customer-Churn.csv`, có 7.043 dòng và 21 cột. Mười một dòng có `TotalCharges` rỗng; đây là giá trị thiếu hợp lệ và được giữ lại để pipeline huấn luyện của Module B impute, không bị coi là record lỗi.

## 2. Các phương án đã cân nhắc

### Phương án 1 - Chỉ local runner

Dễ học và test nhưng không chứng minh được luồng Big Data chạy trên HDFS/YARN. Phương án này không đáp ứng đầy đủ mục tiêu đồ án.

### Phương án 2 - Chỉ Hadoop Streaming

Đúng môi trường Big Data nhưng chậm khi debug, khó viết unit test và dễ lặp lại lỗi nếu mọi logic bị trộn vào shell script.

### Phương án 3 - Dùng chung core logic cho local runner và Hadoop Streaming

Đây là phương án được chọn. Mapper, combiner, partitioner và reducer chứa các hàm Python thuần. Local driver gọi trực tiếp các hàm này; Hadoop entrypoint chuyển đổi giữa `stdin/stdout` và các hàm core. Nhờ vậy cùng một logic được test nhanh ở local và chạy phân tán trên Hadoop.

## 3. Ranh giới kiến trúc

```text
Windows workspace
  ├── Python Module B/C
  ├── PowerShell end-to-end orchestrator
  └── CSV nguồn

WSL Ubuntu 22.04
  ├── Hadoop 3.3.6 + Java 11
  ├── HDFS / YARN
  └── Hadoop Streaming jobs A1-A3, D1-D4

MongoDB
  ├── prediction_details
  ├── evaluation_reports
  └── job_runs
```

Module A và D chạy Hadoop Streaming thật. Module B/C tiếp tục dùng implementation hiện có vì B là scikit-learn pipeline và C đã có local batch runner theo contract. Orchestrator tải TRAIN/TEST từ HDFS về thư mục làm việc, chạy B/C, publish artifact và prediction detail trở lại HDFS, sau đó chạy Module D.

Không format NameNode tự động vì thao tác đó có thể xóa metadata HDFS. Script chỉ kiểm tra daemon và gọi `start-dfs.sh`/`start-yarn.sh` khi cần, sau đó chờ HDFS thoát safe mode.

## 4. Đường dẫn dữ liệu

Mọi execution dùng `runId` hợp lệ và không ghi đè run đã tồn tại.

```text
/customer-churn/input/raw/WA_Fn-UseC_-Telco-Customer-Churn.csv

/customer-churn/runs/<runId>/module-a/
  stage/a1/
  stage/a2/
  valid/valid.csv
  train/train.csv
  test/test.csv
  rejected/rejected.csv
  quality/cleaning_report.json
  manifests/a1_manifest.json
  manifests/a2_manifest.json
  manifests/a3_manifest.json

/customer-churn/models/<modelVersion>/
  churn_pipeline.joblib
  model_manifest.json
  metrics.json

/customer-churn/runs/<runId>/module-c/
  details/prediction_detail.csv
  summary/prediction_summary.json
  rejected/prediction_rejected.csv

/customer-churn/runs/<runId>/module-d/
  evaluation/evaluation.json
  service/service_statistics.json
  segment/segment_statistics.json
  reports/evaluation_report.json
  reports/statistics_report.json
  reports/report_manifest.json
```

Các thư mục `stage/` chứa output trực tiếp của Hadoop Streaming. Bước publish đọc tagged JSON records từ các part files, tạo CSV/JSON dễ đọc và đưa trở lại HDFS. Cách này giữ được xử lý phân tán trong Hadoop nhưng không phụ thuộc `MultipleOutputs`, vốn không được Hadoop Streaming hỗ trợ trực tiếp như Java MapReduce API.

## 5. Streaming protocol

Các stage giao tiếp bằng UTF-8 JSON Lines có key đứng trước dấu tab:

```text
<partitionKey>\t<{"recordType": "...", "payload": {...}}>
```

- Mapper không ghi log vào `stdout`; log và counter debug chỉ ghi `stderr`.
- `stdout` chỉ chứa record hợp lệ cho Hadoop shuffle.
- Dữ liệu CSV được parse bằng thư viện `csv`, không dùng `split(',')`, để không làm hỏng giá trị có dấu phẩy hoặc dấu nháy.
- Record lỗi không làm dừng toàn job; mapper emit record `REJECTED` kèm `errorReason`, `rowNumber` và raw record.
- Lỗi schema toàn file, run trùng, output thiếu hoặc manifest không khớp làm job fail-fast.

## 6. Module A - Data Preparation

### JT-A1 - Validate & Clean

Mapper:

- Bỏ qua đúng một dòng header CSV.
- Kiểm tra đủ 21 cột.
- Trim khoảng trắng và chuẩn hóa category/service values.
- Kiểm tra `customerID` không rỗng.
- Cast `SeniorCitizen`, `tenure`, `MonthlyCharges` và `TotalCharges`.
- Cho phép `TotalCharges` rỗng và lưu thành chuỗi rỗng để pandas đọc thành `NaN`.
- Kiểm tra `Churn` chỉ là `Yes` hoặc `No`.
- Emit `VALID`, `REJECTED` và error counters.

Combiner chỉ cộng counter cục bộ; customer row được truyền nguyên vẹn. Reducer nhóm valid row theo `customerID`, giữ occurrence đầu và chuyển occurrence sau thành rejected duplicate. Output publisher tạo `valid.csv`, `rejected.csv`, counters và manifest.

### JT-A2 - Deterministic Train/Test Split

Mapper tính:

```text
bucket = integer(SHA256(customerID)) % 100
bucket < 20  => TEST
bucket >= 20 => TRAIN
```

Quy tắc này không phụ thuộc thứ tự input hoặc số mapper. Reducer kiểm tra lại duplicate ID và emit tagged `TRAIN`/`TEST`. Publisher tạo hai CSV có cùng schema và `split_manifest.json`.

### JT-A3 - Quality Report

A3 đọc counters/manifests của A1/A2, normalize thành `(runId, metricName, value)`, combiner cộng local metrics và reducer tạo một report duy nhất. Các invariant bắt buộc:

```text
inputRows = validRows + invalidRows
validRows = trainRows + testRows
duplicateTrainTestIds = 0
```

Report có reject rate và thống kê lỗi theo reason.

## 7. Module D - Statistics & Reporting

### JT-D1 - Evaluation

Mapper so sánh `prediction` với `actual` và emit `TP`, `FP`, `TN`, `FN`. Combiner cộng local counts. Reducer tính accuracy, precision, recall và F1 với phép chia an toàn. Khi tất cả `actual` rỗng, report có `status = "N/A"` thay vì lỗi.

### JT-D2 - Service Statistics

Mapper emit `TOTAL` và `CHURN` theo:

- `Contract`
- `InternetService`
- `PaymentMethod`

Reducer trả về `total`, `churn` và `churnRate` trong khoảng `0-1`, được sort ổn định theo dimension/category.

### JT-D3 - Segment Statistics

Mapper chia tenure thành `0-12`, `13-24`, `25-48`, `49+` và thống kê thêm theo `riskLevel`. Reducer trả về total/churn/churnRate cho từng segment.

### JT-D4 - Final Report

D1, D2, D3 được submit song song. Orchestrator đợi và kiểm tra exit code của cả ba job. D4 chỉ chạy khi required output và `_SUCCESS` đều tồn tại. D4 join theo `runId`, kiểm tra `modelVersion`, đánh dấu evaluation `N/A` nếu input không có actual và tạo final report manifest.

## 8. MongoDB, API và dashboard

Importer chạy sau D4 và thực hiện idempotent upsert:

- `prediction_details`: unique key `(runId, customerID)`.
- `evaluation_reports`: unique key `runId`.
- `job_runs`: unique key `runId`.

MongoDB là serving database; HDFS vẫn là batch source of truth. Flask app chỉ đọc MongoDB và không tự tính lại logic thống kê.

Các chức năng tối thiểu:

- Dashboard tổng quan run mới nhất.
- Chọn run để xem KPI và confusion matrix.
- Thống kê theo contract, internet, payment và tenure.
- Tìm kiếm theo `customerID`.
- Lọc theo prediction, risk level và service dimensions.
- Export danh sách đang lọc thành CSV.
- JSON API cho run summary và customer search.

MongoDB có thể được cung cấp bằng Docker Compose. Nếu MongoDB chưa chạy, pipeline Hadoop vẫn hoàn tất; bước serving báo lỗi rõ ràng và có thể chạy lại riêng, không làm mất HDFS reports.

## 9. Tự động hóa môi trường Hadoop

Script WSL thực hiện:

1. Đặt `JAVA_HOME=/usr/lib/jvm/java-11-openjdk-amd64`.
2. Đặt `HADOOP_HOME=/home/ductr/hadoop-3.3.6` khi biến chưa có.
3. Kiểm tra streaming JAR `hadoop-streaming-3.3.6.jar`.
4. Kiểm tra SSH localhost không cần password.
5. Khởi động NameNode/DataNode nếu chưa chạy.
6. Khởi động ResourceManager/NodeManager nếu chưa chạy.
7. Chờ `hdfs dfsadmin -safemode wait` và xác nhận `hdfs dfs -ls /` thành công.

Script không tự format HDFS, không xóa HDFS root và không ghi đè run cũ. Có tùy chọn `--force-clean-run` chỉ xóa đúng `/customer-churn/runs/<runId>` sau khi xác thực `runId`.

## 10. Chú thích và tài liệu cho người mới

Mỗi module có README tiếng Việt giải thích:

- Input và output.
- Vai trò mapper/combiner/partitioner/reducer.
- Ví dụ một record đi qua từng stage.
- Cách chạy local.
- Cách chạy Hadoop Streaming.
- Cách đọc manifest/counters.
- Lỗi thường gặp và cách khắc phục.

Source code dùng docstring tiếng Việt ở public functions và comment trước các đoạn xử lý không hiển nhiên. Không thêm comment lặp lại đúng nội dung của câu lệnh.

## 11. Chiến lược kiểm thử

### Unit tests

- A1: schema, numeric parsing, category normalization, missing `TotalCharges`, rejected reason, duplicate customer.
- A2: split deterministic, boundary bucket, không overlap TRAIN/TEST.
- A3: counter reconciliation và reject rate.
- D1: confusion matrix, metrics, zero division, no-actual.
- D2/D3: aggregation, deterministic ordering, tenure boundary.
- D4: dependency completeness, run/model mismatch.
- Mongo document mapping và query filters.

### Local integration tests

- Module A chạy fixture nhỏ và tạo đủ output/manifest.
- A output train được Module B đọc.
- B artifact được Module C dùng.
- C prediction detail được Module D đọc.
- A → B → C → D đối soát toàn bộ counters.
- Bad rows đi rejected và không tạo partial publish.

### Hadoop integration tests

- Tự khởi động HDFS/YARN.
- Upload fixture lên HDFS.
- Chạy A1-A3 bằng Hadoop Streaming và so sánh với local runner.
- Chạy D1-D4 bằng Hadoop Streaming và so sánh metrics với local runner.
- Chạy full CSV 7.043 dòng và xác nhận `_SUCCESS`, row counts, runId/modelVersion.

Hadoop tests được đánh dấu riêng để unit suite vẫn chạy nhanh. Lệnh verification cuối chạy cả unit/local integration lẫn Hadoop integration.

## 12. Điều kiện hoàn thành

- Module A có A1-A3, đủ mapper/combiner/partitioner/reducer/driver và streaming entrypoints.
- Module D có D1-D4 và chạy D1-D3 song song.
- Full pipeline chạy lại được bằng một PowerShell command từ Windows.
- Hadoop tự được kiểm tra/khởi động, không cần thao tác daemon thủ công.
- Output HDFS đúng paths và có manifest, `_SUCCESS`, `runId`, `modelVersion`.
- MongoDB import và dashboard/API đọc dữ liệu đã publish.
- Tất cả test pass; Hadoop outputs được đối soát với local outputs.
- README và source comments bằng tiếng Việt, phù hợp người mới học.
