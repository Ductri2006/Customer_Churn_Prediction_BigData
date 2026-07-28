param(
    [string]$Python = "python",
    [string]$TrainingInput = "tests/fixtures/telco_small.csv",
    [string]$ModelDirectory = "artifacts/demo-model",
    [string]$RunOutputRoot = "runs",
    [string]$TrainingRunId = "train-demo-001",
    [string]$ModelVersion = "churn-lr-demo-v1",
    [string]$BatchRunId = "batch-demo-001"
)

$ErrorActionPreference = "Stop"

& $Python -m src.module_b.training.train `
    --input $TrainingInput `
    --output-dir $ModelDirectory `
    --training-run-id $TrainingRunId `
    --model-version $ModelVersion `
    --config config/training.json

& $Python -m src.module_c.run `
    --input $TrainingInput `
    --model (Join-Path $ModelDirectory "churn_pipeline.joblib") `
    --output-root $RunOutputRoot `
    --run-id $BatchRunId `
    --expected-model-version $ModelVersion
