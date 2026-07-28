# Bộ sơ đồ Concept 1 — phần của Huy

Các sơ đồ đã được tách theo đúng ranh giới nghiệp vụ và logical job:

1. `01_module_b_training_pipeline_detail.drawio`
   - B1 Feature Preparation
   - B2 Logistic Regression Training
   - B3 Evaluation & Threshold
   - B4 Package & Version
   - Ghi rõ Module B là scikit-learn pipeline, không phải MapReduce.
   - PNG: `01_module_b_training_pipeline_detail.png`

2. `02_jt_c1_batch_scoring_detail.drawio`
   - HDFS/model inputs
   - Control plane fail-fast
   - Mapper setup, record validation, scoring
   - Optional reject counter combiner
   - Partition/Shuffle, reducers, rejected records, output commit.
   - PNG: `02_jt_c1_batch_scoring_detail.png`

3. `03_jt_c2_classify_risk_detail.drawio`
   - Threshold đọc từ artifact
   - Map emit RESULT/RISK/DETAIL
   - Combiner và partition mapping
   - R0 classification, R1 risk, R2 prediction detail
   - Counter reconciliation.
   - PNG: `03_jt_c2_classify_risk_detail.png`

4. `04_jt_c3_run_summary_publish_detail.drawio`
   - Join C1/C2 manifests theo runId
   - Completeness/reconciliation gates
   - Failure branch không publish
   - Atomic publish details/summary/rejected
   - Dependency sang Module D.
   - PNG: `04_jt_c3_run_summary_publish_detail.png`

Màu dùng thống nhất:

- Vàng: HDFS/input/output.
- Xanh dương: scikit-learn training.
- Xanh lá: logical MapReduce jobs/tasks.
- Tím: model artifact/run context.
- Đỏ nhạt: rejected/failure path.
- Cam: Module D/reporting downstream.

## Đồng bộ PNG và draw.io

Bốn file `.drawio` nhúng trực tiếp bản SVG đã duyệt và khóa lớp hình để
draw.io không tự định tuyến lại mũi tên. Vì vậy khi mở, bố cục và đường nối sẽ
giống bản PNG tương ứng.

Khi cần sửa nội dung hoặc bố cục, chỉnh file `.svg` rồi chạy:

```powershell
.\scripts\build_drawio_snapshots.ps1
```

Lệnh trên tạo lại bốn file `.drawio` portable, không phụ thuộc đường dẫn ảnh
bên ngoài.
