# Customer Churn Prediction - Concept 1, DFS-ready local demo

The project implements the lecturer's Concept 1 flow:

`Storage -> InputFormat -> Mapper -> bounded RAM -> Partition/Combine -> Spill/Region -> Reducer -> Storage`

The default demo does **not** require HDFS, Hadoop, YARN, Java or WSL.
`LocalFilesystemStorage` is a single-machine backend that simulates the DFS
storage contract for the demo; it is not a real distributed file system.
`HdfsStorage` and the existing Hadoop Streaming launchers remain optional when
a real cluster is available.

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
predictions and reports using the resolved active model. Without `Churn`, pass
`--model <artifact>` for prediction-only processing; the CSV is never
retrained.

## Web

```powershell
$env:INGEST_OUTPUT_ROOT = ".runtime"
$env:MODELS_ROOT = ".runtime/models"
python -m src.serving.app
```

- `POST /api/ingest`: synchronous multipart CSV ingestion (`file`, `ingestId`)
- `POST /api/predict`: single-customer prediction
- Existing dashboard/search/run endpoints are unchanged.

## Optional real HDFS

Use `config/storage.hdfs.example.json` with the `HdfsStorage` adapter, or keep
using `scripts/run_concept1.ps1` and `scripts/hadoop/*`. The adapter never turns
an `hdfs://` URI into `pathlib.Path`; it uses `hdfs dfs` for staging,
`_SUCCESS`, immutable publish and cleanup.

The installed Hadoop CLI reports `fs.defaultFS=file:///`, so no distributed
NameNode/DataNode cluster is available. Real distributed HDFS integration is
`NOT RUN - cluster unavailable`; the HDFS command contract is covered by tests.

## Documentation

- [Architecture](docs/architecture.md)
- [Storage backends](docs/storage_backends.md)
- [Local RAM buffer](docs/local_ram_buffer.md)
- [Ingestion routing](docs/ingestion.md)
- [Model registry and quality gate](docs/model_registry.md)
- [Hadoop memory settings](docs/hadoop_memory.md)
- [Deployment](docs/deployment.md)
- [Concept 1 module diagrams](docs/diagrams)
