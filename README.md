# Customer Churn Prediction — Concept 1 Hadoop

Đồ án triển khai pipeline dự đoán khách hàng rời mạng theo Concept 1:

`CSV → HDFS → Module A → Module B → Module C → Module D`

Toàn bộ pipeline runtime chạy bằng Hadoop Streaming trên HDFS/YARN. Không có
chế độ chạy local cho pipeline; các driver Python trong `src/module_*/jobs/`
chỉ là contract/unit-test helpers.

## Các module

- **Module A:** JT-A1 validate/clean, JT-A2 tạo TRAIN/TEST deterministic, JT-A3
  quality report.
- **Module B:** train model trên Hadoop Streaming, đóng gói
  `churn_pipeline.joblib`, manifest và metrics lên HDFS.
- **Module C:** JT-C1 batch scoring, JT-C2 classify/risk, JT-C3 summary và
  reconciliation. C1/C2 dùng Java `ChurnPartitioner` để phân luồng reducer.
- **Module D:** JT-D1 evaluation, JT-D2 service statistics, JT-D3 segment
  statistics và JT-D4 final report.

Mỗi stage ghi vào thư mục staging riêng và chỉ rename sang output cuối sau khi
đủ `_SUCCESS`. Run hoặc model version đã tồn tại sẽ bị từ chối ghi đè.

## Chuẩn bị Hadoop trên WSL

Môi trường được hỗ trợ là Ubuntu/WSL với Hadoop 3.3.6, Java 11 và SSH
localhost không mật khẩu. Có thể dùng các script tự động:

```powershell
wsl.exe -d Ubuntu -- bash scripts/hadoop/configure_single_node.sh --initialize-if-empty
wsl.exe -d Ubuntu -- bash scripts/hadoop/bootstrap_hadoop_python.sh
```

Các wrapper `run_module_*.ps1` tự gọi những script `.sh` này. Cấu hình dùng
`fs.defaultFS=hdfs://localhost:9000` và
`mapreduce.framework.name=yarn`; pipeline sẽ từ chối cấu hình `file:///`.

## Chạy toàn bộ Concept 1

Chạy từ PowerShell tại thư mục repository:

```powershell
powershell -ExecutionPolicy Bypass -File scripts/run_concept1.ps1 `
  -InputCsv data/WA_Fn-UseC_-Telco-Customer-Churn.csv `
  -RunId concept1-final-7043 `
  -TrainingRunId train-final-7043 `
  -ModelVersion churn-final-7043-v1 `
  -Distro Ubuntu `
  -InitializeHdfsIfEmpty
```

Lệnh trên tự khởi động/check HDFS và YARN, chạy A1–A3, B, C1–C3, D1–D4
và kiểm tra reconciliation cuối cùng. Các output nằm trên HDFS:

```text
/customer-churn/runs/<RunId>/module-a
/customer-churn/runs/<RunId>/module-c
/customer-churn/runs/<RunId>/module-d
/customer-churn/models/<ModelVersion>
```

Có thể chạy từng phần khi cần:

```powershell
.\scripts\hadoop\run_module_a.ps1 -InputCsv data/WA_Fn-UseC_-Telco-Customer-Churn.csv `
  -RunId concept1-final-7043 -Distro Ubuntu
.\scripts\hadoop\run_module_bc.ps1 -RunId concept1-final-7043 `
  -TrainingRunId train-final-7043 -ModelVersion churn-final-7043-v1 -Distro Ubuntu
.\scripts\hadoop\run_module_d.ps1 `
  -InputHdfs /customer-churn/runs/concept1-final-7043/module-c `
  -RunId concept1-final-7043 -ModelVersion churn-final-7043-v1 -Distro Ubuntu
```

Kiểm chứng:

```bash
bash scripts/hadoop/verify_concept1.sh \
  --run-id concept1-final-7043 \
  --model-version churn-final-7043-v1 \
  --hdfs-root /customer-churn
```

Kết quả hợp lệ phải in `CONCEPT1_HADOOP_SUCCESS` cùng
`inputRows = scoredRows + rejectedRows`.

## Web dashboard và sơ đồ

HDFS vẫn là source-of-truth. Nếu cần chạy web/MongoDB, chỉ fetch các file đã
được commit trên HDFS bằng `scripts/hadoop/fetch_hdfs_path.ps1`, sau đó dùng
`scripts/run_web.ps1` với bản model đã fetch; bước này không thay đổi pipeline
MapReduce.

Có thể thực hiện toàn bộ bước serving bằng một lệnh:

```powershell
powershell -ExecutionPolicy Bypass -File scripts/run_serving_from_hdfs.ps1 `
  -RunId concept1-final-7043 `
  -ModelVersion churn-final-7043-v1 `
  -MongoUri mongodb://127.0.0.1:27017 `
  -Database customer_churn `
  -Distro Ubuntu
```

Script kiểm tra/khởi động MongoDB, fetch output đã commit từ HDFS, upsert vào
MongoDB và mở web tại `http://127.0.0.1:5000`. Nếu Windows service không thể
khởi động do thiếu quyền Administrator, script chạy user-mode `mongod` với dữ
liệu tại `.runtime/mongodb` và giới hạn WiredTiger cache 256 MB.

Thêm `-NoWeb` nếu chỉ cần fetch và import MongoDB, không mở Flask server.

- [Architecture](docs/architecture.md)
- [Concept 1 end-to-end diagrams](docs/diagrams/concept1_full/README.md)
- [Module B/C diagrams của Huy](docs/diagrams/concept1_huy/README.md)
- [Model contract](docs/contracts/model_contract.md)
- [Prediction contract](docs/contracts/prediction_contract.md)
- [Hướng dẫn WSL/Hadoop](docs/hadoop_wsl_setup_vi.md)

## Kiểm thử

```powershell
python -m unittest discover -s tests -v
```

Các test protocol kiểm tra mapper/combiner/reducer; kiểm thử tích hợp Hadoop
được chạy trực tiếp bằng các script WSL ở trên.
