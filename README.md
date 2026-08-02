# Customer Churn Prediction - Concept 1 với DFS local

The project implements the lecturer's Concept 1 flow:

`Storage -> InputFormat -> Mapper -> bounded RAM -> Partition/Combine -> Spill/Region -> Reducer -> Storage`

Đồ án chỉ dùng abstraction `DFS` chạy trên filesystem local để nhẹ máy.
`LocalFilesystemStorage` quản lý đường dẫn, staging, `_SUCCESS` và publish bất
biến. Dữ liệu bền vững nằm trong thư mục DFS; RAM chỉ giữ map output tạm thời.

## Main capabilities

- Module A validates, cleans and splits data.
- Module B keeps the existing `ColumnTransformer + LogisticRegression` and
  `artifactFormatVersion=1` contract.
- Module C scores batches with one pinned model version and keeps all existing
  prediction CSV/JSON contracts.
- Module D evaluates labeled rows and creates service/segment reports; for an
  unlabeled batch its evaluation is `N/A`.
- Local MapReduce uses a bounded `maxRecords`/`maxBytes` RAM buffer, partitioned
  spill files and iterator reducers. RAM is temporary, not durable storage.
- A new labeled CSV automatically performs deterministic batch retraining,
  quality-gated promotion and reporting. An unlabeled CSV is prediction-only.
  Predicted labels are never used as `Churn` training labels.
- The append-only registry supports candidate, promotion, rejection and
  rollback events. Flask resolves a newly promoted model on the next request
  without restart.

## Install and test

```powershell
python -m venv .venv
.\.venv\Scripts\python -m pip install -r requirements.txt
.\.venv\Scripts\python -m unittest discover -s tests -v
```

## Local ingestion

```powershell
python -m src.ingestion.orchestrator `
  --input data/WA_Fn-UseC_-Telco-Customer-Churn.csv `
  --output-root .runtime `
  --ingest-id ingest-001
```

With `Churn`, the command creates an immutable dataset version, trains a
candidate, evaluates the quality gate, promotes/rejects it, then produces
predictions and reports using the resolved active model. Without `Churn`, the
active registry model is selected automatically; `--model <artifact>` can still
pin an explicit artifact. Unlabeled CSV data is never retrained.

Có thể chạy cùng luồng bằng PowerShell:

```powershell
.\scripts\run_concept1.ps1 `
  -InputCsv data\WA_Fn-UseC_-Telco-Customer-Churn.csv `
  -OutputRoot .runtime `
  -IngestId concept1-final
```

## Web

```powershell
$env:INGEST_OUTPUT_ROOT = ".runtime"
$env:MODELS_ROOT = ".runtime/models"
python -m src.serving.app
```

- `POST /api/ingest`: synchronous multipart CSV ingestion (`file`, `ingestId`)
- `POST /api/predict`: single-customer prediction
- Existing dashboard/search/run endpoints are unchanged.

## Documentation

- [Detailed full-project Concept 1 diagram](docs/diagrams/concept1_full_project_detailed.svg)
- [Architecture](docs/architecture.md)
- [Storage backends](docs/storage_backends.md)
- [Local RAM buffer](docs/local_ram_buffer.md)
- [Ingestion routing](docs/ingestion.md)
- [Model registry and quality gate](docs/model_registry.md)
- [Deployment](docs/deployment.md)
- [Concept 1 module diagrams](docs/diagrams)
