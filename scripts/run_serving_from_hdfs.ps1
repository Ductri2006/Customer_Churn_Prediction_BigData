param(
    [Parameter(Mandatory = $true)][string]$RunId,
    [Parameter(Mandatory = $true)][string]$ModelVersion,
    [string]$HdfsRoot = "/customer-churn",
    [string]$MongoUri = "mongodb://127.0.0.1:27017",
    [string]$Database = "customer_churn",
    [string]$Distro = "",
    [int]$Port = 5000,
    [switch]$NoWeb
)

$ErrorActionPreference = "Stop"
$repoRoot = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
$python = Join-Path $repoRoot ".venv\Scripts\python.exe"
if (-not (Test-Path -LiteralPath $python -PathType Leaf)) {
    throw "Chua co .venv. Chay: python -m venv .venv; .\.venv\Scripts\python.exe -m pip install -r requirements.txt"
}

$mongoEndpoint = [Uri]$MongoUri
if ($mongoEndpoint.Host -in @("localhost", "127.0.0.1")) {
    & (Join-Path $PSScriptRoot "ensure_mongodb.ps1") `
        -BindIp "127.0.0.1" `
        -Port $mongoEndpoint.Port `
        -RepoRoot $repoRoot
}

$inputRoot = Join-Path $repoRoot ".runtime\web-input\$RunId"
$validCsv = Join-Path $inputRoot "valid.csv"
$predictionCsv = Join-Path $inputRoot "prediction_detail.csv"
$finalReport = Join-Path $inputRoot "final_report.json"
$modelArtifact = Join-Path $inputRoot "churn_pipeline.joblib"

function Get-HdfsArtifact {
    param(
        [Parameter(Mandatory = $true)][string]$HdfsPath,
        [Parameter(Mandatory = $true)][string]$LocalPath
    )
    if (Test-Path -LiteralPath $LocalPath -PathType Leaf) {
        return
    }
    & (Join-Path $PSScriptRoot "hadoop\fetch_hdfs_path.ps1") `
        -HdfsPath $HdfsPath `
        -LocalPath $LocalPath `
        -Distro $Distro
}

Get-HdfsArtifact `
    -HdfsPath "$HdfsRoot/runs/$RunId/module-a/valid/valid.csv" `
    -LocalPath $validCsv
Get-HdfsArtifact `
    -HdfsPath "$HdfsRoot/runs/$RunId/module-c/details/prediction_detail.csv" `
    -LocalPath $predictionCsv
Get-HdfsArtifact `
    -HdfsPath "$HdfsRoot/runs/$RunId/module-d/reports/final_report.json" `
    -LocalPath $finalReport
Get-HdfsArtifact `
    -HdfsPath "$HdfsRoot/models/$ModelVersion/churn_pipeline.joblib" `
    -LocalPath $modelArtifact

& $python -m src.serving.import_reports `
    --cleaned-customers $validCsv `
    --prediction-detail $predictionCsv `
    --final-report $finalReport `
    --mongo-uri $MongoUri `
    --database $Database
if ($LASTEXITCODE -ne 0) {
    throw "Import MongoDB that bai voi exit code $LASTEXITCODE"
}

Write-Output "SERVING_DATA_READY=$RunId"
if ($NoWeb) {
    exit 0
}
& (Join-Path $PSScriptRoot "run_web.ps1") `
    -ModelPath $modelArtifact `
    -MongoUri $MongoUri `
    -Database $Database `
    -Port $Port
