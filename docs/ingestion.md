# Immutable CSV ingestion

Run:

```powershell
python -m src.ingestion.orchestrator --input customers.csv --output-root .runtime --ingest-id ingest-001 --model path/to/churn_pipeline.joblib
```

The inspector accepts exactly one of two schemas:

- `UNLABELED`: `customerID` plus the 19 feature columns. The CSV is validated,
  published as an immutable dataset version, and optionally predicted with one
  pinned model version. It is never retrained and no `Churn` column is invented.
- `LABELED`: the same columns plus the real `Churn` label. With automatic
  retraining enabled, the exact route is Module A (validate/clean and 80/20
  split) -> Module B (candidate/gate) -> Module C (prediction) -> Module D
  (reporting). With `--no-auto-retrain`, it stops at `READY_FOR_CANDIDATE`.

Duplicate `customerID` values inside one CSV reject the ingest before publish.
An ID seen in an older local dataset produces a warning only; datasets are not
merged or overwritten. Successful versions live under
`datasets/<datasetVersion>/` and contain raw input, schema/checksum metadata,
manifest and `_SUCCESS`.
