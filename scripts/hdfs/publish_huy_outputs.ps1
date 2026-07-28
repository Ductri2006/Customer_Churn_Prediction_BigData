param(
    [Parameter(Mandatory = $true)][string]$LocalModelDirectory,
    [Parameter(Mandatory = $true)][string]$LocalRunDirectory,
    [Parameter(Mandatory = $true)][string]$HdfsModelDirectory,
    [Parameter(Mandatory = $true)][string]$HdfsRunDirectory
)

$ErrorActionPreference = "Stop"
$modelPath = [System.IO.Path]::GetFullPath($LocalModelDirectory)
$runPath = [System.IO.Path]::GetFullPath($LocalRunDirectory)
if (-not (Test-Path -LiteralPath (Join-Path $modelPath "churn_pipeline.joblib"))) {
    throw "Model artifact is missing from $modelPath"
}
if (-not (Test-Path -LiteralPath (Join-Path $runPath "module-c/_SUCCESS"))) {
    throw "Module C run is incomplete: $runPath"
}

& hdfs dfs -test -e $HdfsModelDirectory
if ($LASTEXITCODE -eq 0) { throw "Refusing to overwrite HDFS model directory: $HdfsModelDirectory" }
& hdfs dfs -test -e $HdfsRunDirectory
if ($LASTEXITCODE -eq 0) { throw "Refusing to overwrite HDFS run directory: $HdfsRunDirectory" }

& hdfs dfs -mkdir -p $HdfsModelDirectory
if ($LASTEXITCODE -ne 0) { throw "Unable to create HDFS model directory" }
& hdfs dfs -put (Join-Path $modelPath "*") $HdfsModelDirectory
if ($LASTEXITCODE -ne 0) { throw "Unable to publish model artifacts" }

& hdfs dfs -mkdir -p $HdfsRunDirectory
if ($LASTEXITCODE -ne 0) { throw "Unable to create HDFS run directory" }
& hdfs dfs -put (Join-Path $runPath "*") $HdfsRunDirectory
if ($LASTEXITCODE -ne 0) { throw "Unable to publish Module C run" }
