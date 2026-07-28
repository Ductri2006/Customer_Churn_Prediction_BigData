param(
    [Parameter(Mandatory = $true)][string]$InputCsv,
    [Parameter(Mandatory = $true)][string]$RunId,
    [Parameter(Mandatory = $true)][string]$TrainingRunId,
    [Parameter(Mandatory = $true)][string]$ModelVersion,
    [ValidateSet("Local", "Hadoop")][string]$Mode = "Local",
    [string]$OutputRoot = "artifacts\concept1",
    [string]$HdfsRoot = "/customer-churn",
    [string]$Distro = "Ubuntu-22.04"
)

$ErrorActionPreference = "Stop"
$repoRoot = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
$inputPath = (Resolve-Path $InputCsv).Path
$python = Join-Path $repoRoot ".venv\Scripts\python.exe"
if (-not (Test-Path -LiteralPath $python)) {
    throw "Khong tim thay virtual environment: $python"
}
$outputPath = [System.IO.Path]::GetFullPath((Join-Path $repoRoot $OutputRoot))
New-Item -ItemType Directory -Force -Path $outputPath | Out-Null

if ($Mode -eq "Local") {
    & $python -m src.concept1 `
        --input $inputPath `
        --output-root $outputPath `
        --run-id $RunId `
        --training-run-id $TrainingRunId `
        --model-version $ModelVersion
    if ($LASTEXITCODE -ne 0) { throw "Concept 1 local that bai voi exit code $LASTEXITCODE" }
    exit 0
}

# Hadoop mode: A va D chay tren HDFS; B/C van dung Python local theo thiet ke.
$aScript = Join-Path $repoRoot "scripts\hadoop\run_module_a.ps1"
& powershell -ExecutionPolicy Bypass -File $aScript `
    -InputCsv $inputPath -RunId $RunId -HdfsRoot $HdfsRoot -Distro $Distro -RepoRoot $repoRoot
if ($LASTEXITCODE -ne 0) { throw "Module A Hadoop that bai" }

$work = Join-Path $outputPath ("hadoop-work\" + $RunId)
if (Test-Path -LiteralPath $work) { throw "Hadoop work directory da ton tai: $work" }
New-Item -ItemType Directory -Force -Path $work | Out-Null
$fetchScript = Join-Path $repoRoot "scripts\hadoop\fetch_hdfs_path.ps1"
$trainCsv = Join-Path $work "train.csv"
$testCsv = Join-Path $work "test.csv"
& powershell -ExecutionPolicy Bypass -File $fetchScript `
    -HdfsPath "$HdfsRoot/runs/$RunId/module-a/train/train.csv" `
    -LocalPath $trainCsv -Distro $Distro
& powershell -ExecutionPolicy Bypass -File $fetchScript `
    -HdfsPath "$HdfsRoot/runs/$RunId/module-a/test/test.csv" `
    -LocalPath $testCsv -Distro $Distro
if ($LASTEXITCODE -ne 0) { throw "Fetch A2 train/test that bai" }

$modelDir = Join-Path $work "model"
& $python -m src.module_b.training.train `
    --input $trainCsv --output-dir $modelDir `
    --training-run-id $TrainingRunId --model-version $ModelVersion
if ($LASTEXITCODE -ne 0) { throw "Module B training that bai" }
$publishTree = Join-Path $repoRoot "scripts\hadoop\publish_local_tree.ps1"
& powershell -ExecutionPolicy Bypass -File $publishTree `
    -LocalRoot $modelDir -HdfsDestination "$HdfsRoot/models/$ModelVersion" -Distro $Distro

$cRuns = Join-Path $work "c-runs"
& $python -m src.module_c.run `
    --input $testCsv --model (Join-Path $modelDir "churn_pipeline.joblib") `
    --output-root $cRuns --run-id $RunId --expected-model-version $ModelVersion
if ($LASTEXITCODE -ne 0) { throw "Module C local that bai" }
$cTree = Join-Path $cRuns "$RunId\module-c"
& powershell -ExecutionPolicy Bypass -File $publishTree `
    -LocalRoot $cTree -HdfsDestination "$HdfsRoot/runs/$RunId/module-c" -Distro $Distro

$dScript = Join-Path $repoRoot "scripts\hadoop\run_module_d.ps1"
& powershell -ExecutionPolicy Bypass -File $dScript `
    -InputHdfs "$HdfsRoot/runs/$RunId/module-c/details/prediction_detail.csv" `
    -RunId $RunId -ModelVersion $ModelVersion -HdfsRoot $HdfsRoot -Distro $Distro -RepoRoot $repoRoot
if ($LASTEXITCODE -ne 0) { throw "Module D Hadoop that bai" }

Write-Output "Concept 1 Hadoop da hoan tat: $HdfsRoot/runs/$RunId"
