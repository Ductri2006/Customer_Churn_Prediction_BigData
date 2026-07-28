param(
    [Parameter(Mandatory = $true)][string]$ModelPath,
    [string]$MongoUri = "mongodb://localhost:27017",
    [string]$Database = "customer_churn",
    [int]$Port = 5000,
    [int]$UploadMaxMb = 10,
    [int]$UploadMaxRows = 10000
)

$ErrorActionPreference = "Stop"
[Console]::OutputEncoding = [System.Text.UTF8Encoding]::new($false)

$repoRoot = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
$missingModelMessage = [regex]::Unescape("Kh\u00F4ng t\u00ECm th\u1EA5y model")
$resolvedModel = $null
try {
    $resolvedModel = (Resolve-Path -LiteralPath $ModelPath -ErrorAction Stop).Path
} catch {
    throw "${missingModelMessage}: $ModelPath"
}
if (-not (Test-Path -LiteralPath $resolvedModel -PathType Leaf)) {
    throw "${missingModelMessage}: $ModelPath"
}

$python = Join-Path $repoRoot ".venv\Scripts\python.exe"
if (-not (Test-Path -LiteralPath $python -PathType Leaf)) {
    throw "Khong tim thay virtual environment: $python"
}

$env:MODEL_PATH = $resolvedModel
$env:MONGO_URI = $MongoUri
$env:MONGO_DATABASE = $Database
$env:PORT = [string]$Port
$env:UPLOAD_MAX_MB = [string]$UploadMaxMb
$env:UPLOAD_MAX_ROWS = [string]$UploadMaxRows
$env:WEB_ARTIFACT_ROOT = Join-Path $repoRoot "artifacts\web"

Set-Location $repoRoot
& $python -m src.serving.app
exit $LASTEXITCODE
