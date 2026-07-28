param(
    [Parameter(Mandatory = $true)][string]$HdfsTrainPath,
    [Parameter(Mandatory = $true)][string]$HdfsBatchPath,
    [Parameter(Mandatory = $true)][string]$LocalWorkDirectory
)

$ErrorActionPreference = "Stop"
$resolvedWork = [System.IO.Path]::GetFullPath($LocalWorkDirectory)
New-Item -ItemType Directory -Force -Path $resolvedWork | Out-Null

& hdfs dfs -test -e $HdfsTrainPath
if ($LASTEXITCODE -ne 0) { throw "HDFS TRAIN path does not exist: $HdfsTrainPath" }
& hdfs dfs -test -e $HdfsBatchPath
if ($LASTEXITCODE -ne 0) { throw "HDFS batch path does not exist: $HdfsBatchPath" }

& hdfs dfs -get -f $HdfsTrainPath (Join-Path $resolvedWork "train.csv")
if ($LASTEXITCODE -ne 0) { throw "Unable to fetch TRAIN input from HDFS" }
& hdfs dfs -get -f $HdfsBatchPath (Join-Path $resolvedWork "batch.csv")
if ($LASTEXITCODE -ne 0) { throw "Unable to fetch batch input from HDFS" }
