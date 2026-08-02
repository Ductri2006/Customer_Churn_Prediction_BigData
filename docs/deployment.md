# Chạy đồ án trên máy local

## Lightweight local demo

Install Python dependencies, chạy `scripts/run_concept1.ps1`, rồi đặt
`INGEST_OUTPUT_ROOT=.runtime` và `MODELS_ROOT=.runtime/models` trước khi chạy
`python -m src.serving.app`. Tất cả dataset, model, prediction và report được
lưu dưới DFS root local. Không cần cài thêm dịch vụ lưu trữ hay runtime Java.
