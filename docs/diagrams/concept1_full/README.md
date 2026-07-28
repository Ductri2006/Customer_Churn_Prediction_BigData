# Sơ đồ tổng đồ án — Concept 1

File tổng hợp `Concept_1_Customer_Churn_Corrected.drawio` gồm tám trang:

1. Tổng quan end-to-end.
2. Luồng và quyền sở hữu dữ liệu HDFS.
3. Module A — Data Preparation.
4. Module B — Model Training.
5. Module C — JT-C1 Batch Scoring.
6. Module C — JT-C2 Classify & Risk.
7. Module C — JT-C3 Summary & Publish.
8. Module D — Statistics & Reporting.

Quy ước:

- Vàng: HDFS.
- Xanh lá: logical MapReduce job.
- Xanh dương: scikit-learn training.
- Tím: UI, model metadata hoặc dependency.
- Cam: MongoDB/report serving.
- Mũi tên liền: luồng dữ liệu.
- Mũi tên tím đứt: dependency hoặc model metadata.

Mỗi trang `.drawio` nhúng bản SVG đã duyệt để giữ nguyên bố cục và hướng mũi
tên khi mở trên diagrams.net.
