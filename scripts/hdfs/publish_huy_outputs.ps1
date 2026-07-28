param(
    [Parameter(Mandatory = $true)][string]$LocalModelDirectory,
    [Parameter(Mandatory = $true)][string]$LocalRunDirectory,
    [Parameter(Mandatory = $true)][string]$HdfsModelDirectory,
    [Parameter(Mandatory = $true)][string]$HdfsRunDirectory
)

$ErrorActionPreference = "Stop"

function Get-HdfsParentPath {
    param([string]$Path)
    $normalized = $Path.TrimEnd("/")
    $index = $normalized.LastIndexOf("/")
    if ($index -le 0) { return "/" }
    return $normalized.Substring(0, $index)
}

function Invoke-Hdfs {
    & hdfs dfs @args
    if ($LASTEXITCODE -ne 0) {
        throw "HDFS command failed: hdfs dfs $($args -join ' ')"
    }
}

function Test-HdfsPath {
    param([string]$Path)
    & hdfs dfs -test -e $Path
    return $LASTEXITCODE -eq 0
}

function Publish-HdfsDirectoryAtomically {
    param(
        [string]$LocalDirectory,
        [string]$FinalDirectory,
        [string]$StagingDirectory
    )
    if (Test-HdfsPath $FinalDirectory) {
        throw "Refusing to overwrite HDFS output: $FinalDirectory"
    }
    Invoke-Hdfs -mkdir -p $StagingDirectory
    $files = Get-ChildItem -LiteralPath $LocalDirectory -Recurse -File
    if (-not $files) {
        throw "No files to publish from $LocalDirectory"
    }
    foreach ($file in $files) {
        $relativePath = [System.IO.Path]::GetRelativePath(
            $LocalDirectory,
            $file.FullName
        ).Replace("\", "/")
        $relativeParent = [System.IO.Path]::GetDirectoryName($relativePath)
        $hdfsParent = if ($relativeParent) {
            $StagingDirectory.TrimEnd("/") + "/" + $relativeParent.Replace("\", "/")
        } else {
            $StagingDirectory
        }
        Invoke-Hdfs -mkdir -p $hdfsParent
        Invoke-Hdfs -put -f $file.FullName $hdfsParent
    }
    Invoke-Hdfs -mkdir -p (Get-HdfsParentPath $FinalDirectory)
    Invoke-Hdfs -mv $StagingDirectory $FinalDirectory
}

$modelPath = [System.IO.Path]::GetFullPath($LocalModelDirectory)
$runPath = [System.IO.Path]::GetFullPath($LocalRunDirectory)
$moduleCRunPath = if (
    Test-Path -LiteralPath (Join-Path $runPath "module-c/_SUCCESS")
) {
    Join-Path $runPath "module-c"
} else {
    $runPath
}

foreach ($requiredModelFile in @(
    "churn_pipeline.joblib",
    "model_manifest.json",
    "metrics.json",
    "_SUCCESS"
)) {
    if (-not (Test-Path -LiteralPath (Join-Path $modelPath $requiredModelFile))) {
        throw "Model artifact is incomplete: $requiredModelFile"
    }
}
if (-not (Test-Path -LiteralPath (Join-Path $moduleCRunPath "_SUCCESS"))) {
    throw "Module C run is incomplete: $moduleCRunPath"
}

$suffix = [guid]::NewGuid().ToString("N")
$modelStaging = "$HdfsModelDirectory.__staging__$suffix"
$runStaging = "$HdfsRunDirectory.__staging__$suffix"

foreach ($finalPath in @($HdfsModelDirectory, $HdfsRunDirectory)) {
    if (Test-HdfsPath $finalPath) {
        throw "Refusing to overwrite HDFS output: $finalPath"
    }
}

try {
    Publish-HdfsDirectoryAtomically `
        -LocalDirectory $modelPath `
        -FinalDirectory $HdfsModelDirectory `
        -StagingDirectory $modelStaging
    Publish-HdfsDirectoryAtomically `
        -LocalDirectory $moduleCRunPath `
        -FinalDirectory $HdfsRunDirectory `
        -StagingDirectory $runStaging
}
catch {
    foreach ($stagingPath in @($modelStaging, $runStaging)) {
        if (Test-HdfsPath $stagingPath) {
            & hdfs dfs -rm -r -skipTrash $stagingPath | Out-Null
        }
    }
    throw
}

Write-Output "MODEL_PUBLISHED=$HdfsModelDirectory"
Write-Output "RUN_PUBLISHED=$HdfsRunDirectory"
