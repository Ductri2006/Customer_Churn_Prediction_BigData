param(
    [Parameter(Mandatory = $true)][string]$InputCsv,
    [string]$OutputRoot = ".runtime",
    [Parameter(Mandatory = $true)][string]$IngestId
)

$ErrorActionPreference = "Stop"
$repoRoot = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
$inputPath = (Resolve-Path -LiteralPath $InputCsv).Path
$outputPath = if ([System.IO.Path]::IsPathRooted($OutputRoot)) {
    $OutputRoot
} else {
    Join-Path $repoRoot $OutputRoot
}

$venvPython = Join-Path $repoRoot ".venv\Scripts\python.exe"
$python = if (Test-Path -LiteralPath $venvPython -PathType Leaf) {
    $venvPython
} else {
    "python"
}

Set-Location $repoRoot
& $python -m src.ingestion.orchestrator `
    --input $inputPath `
    --output-root $outputPath `
    --ingest-id $IngestId

if ($LASTEXITCODE -ne 0) {
    throw "Concept 1 pipeline failed with exit code $LASTEXITCODE"
}

Write-Output "CONCEPT1_DFS_SUCCESS"
Write-Output "DFS_ROOT=$outputPath"
Write-Output "INGEST_ID=$IngestId"
