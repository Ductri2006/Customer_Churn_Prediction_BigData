# Customer Churn Prediction - Concept 1 với DFS local

The project implements the lecturer's Concept 1 flow:

`Storage -> InputFormat -> Mapper -> bounded RAM -> Partition/Combine -> Spill/Region -> Reducer -> Storage`

Đồ án chỉ dùng abstraction `DFS` chạy trên filesystem local để nhẹ máy.
`LocalFilesystemStorage` quản lý đường dẫn, staging, `_SUCCESS` và publish bất
biến. Dữ liệu bền vững nằm trong thư mục DFS; RAM chỉ giữ map output tạm thời.

## Main capabilities

- Module A validates/cleans, then owns the deterministic 80% TRAIN / 20% final
  TEST boundary.
- Module B keeps the existing `ColumnTransformer + LogisticRegression` and
  `artifactFormatVersion=1` contract.
- Module C scores batches with one pinned model version and keeps all existing
  prediction CSV/JSON contracts.
- Module D evaluates labeled rows and creates service/segment reports; for an
  unlabeled batch its evaluation is `N/A`.
- Local MapReduce uses three real concurrent mapper tasks (M1/M2/M3), one
  bounded `maxRecords`/`maxBytes` RAM buffer per task, partitioned spill regions
  and iterator reducers. RAM and spill regions are temporary, not durable
  storage.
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

With `Churn`, the exact sequence is `Module A -> Module B -> Module C -> Module
D`: create an immutable dataset version; validate/clean and split in A; train,
evaluate and promote/reject in B; predict with the resolved active model in C;
then publish reports in D. Without `Churn`, the exact sequence is `Module C ->
Module D` with the active registry model. `--model <artifact>` can still pin an
explicit artifact. Unlabeled CSV data is never retrained.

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

- [Editable diagrams.net / draw.io Concept 1 diagram](docs/diagrams/concept1_full_project_detailed.drawio)
- [Editable detailed Module A/B/C/D diagrams](docs/diagrams/concept1_modules_a_b_c_d_detailed.drawio)
- [Detailed full-project Concept 1 diagram](docs/diagrams/concept1_full_project_detailed.svg)
- [Architecture](docs/architecture.md)
- [Storage backends](docs/storage_backends.md)
- [Local RAM buffer](docs/local_ram_buffer.md)
- [Ingestion routing](docs/ingestion.md)
- [Model registry and quality gate](docs/model_registry.md)
- [Deployment](docs/deployment.md)
- [Concept 1 module diagrams](docs/diagrams)
