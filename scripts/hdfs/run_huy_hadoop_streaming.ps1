param(
    [Parameter(Mandatory = $true)][string]$HdfsTrainPath,
    [Parameter(Mandatory = $true)][string]$HdfsBatchPath,
    [Parameter(Mandatory = $true)][string]$HdfsModelDirectory,
    [Parameter(Mandatory = $true)][string]$HdfsRunDirectory,
    [Parameter(Mandatory = $true)][string]$TrainingRunId,
    [Parameter(Mandatory = $true)][string]$ModelVersion,
    [Parameter(Mandatory = $true)][string]$PredictionRunId,
    [string]$HdfsModuleASuccessPath = "",
    [string]$LocalWorkDirectory = "build/hadoop-runs",
    [string]$PythonCommand = "python",
    [string]$TrainingConfig = "config/training.json",
    [string]$StreamingJar = "",
    [int]$C1Reducers = 3,
    [int]$C2Reducers = 3,
    [int]$HadoopDriverHeapMb = 384,
    [switch]$BatchWithoutActual
)

$ErrorActionPreference = "Stop"
$repositoryRoot = [System.IO.Path]::GetFullPath((Join-Path $PSScriptRoot "../.."))

function Join-HdfsPath {
    param([string]$Base, [string]$Child)
    return $Base.TrimEnd("/") + "/" + $Child.TrimStart("/")
}

function Get-HdfsParentPath {
    param([string]$Path)
    $normalized = $Path.TrimEnd("/")
    $index = $normalized.LastIndexOf("/")
    if ($index -le 0) { return "/" }
    return $normalized.Substring(0, $index)
}

function ConvertTo-FileUri {
    param([string]$Path)
    return ([System.Uri]::new([System.IO.Path]::GetFullPath($Path))).AbsoluteUri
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

function Put-LocalDirectory {
    param([string]$LocalDirectory, [string]$HdfsDirectory)
    Invoke-Hdfs -mkdir -p $HdfsDirectory
    $files = Get-ChildItem -LiteralPath $LocalDirectory -File
    if (-not $files) {
        throw "No files to publish from $LocalDirectory"
    }
    foreach ($file in $files) {
        Invoke-Hdfs -put -f $file.FullName $HdfsDirectory
    }
}

function Invoke-StreamingJob {
    param(
        [string]$JobName,
        [string[]]$Inputs,
        [string]$Output,
        [string]$Mapper,
        [string]$Reducer,
        [string]$Combiner,
        [int]$Reducers,
        [hashtable]$Environment,
        [switch]$UseChurnPartitioner
    )

    if (Test-HdfsPath $Output) {
        throw "Hadoop output already exists: $Output"
    }

    $distributedFiles = "$(ConvertTo-FileUri $bundlePath),$(ConvertTo-FileUri $modelArtifactPath)"
    $arguments = [System.Collections.Generic.List[string]]::new()
    $arguments.Add($StreamingJar)
    $arguments.Add("-D")
    $arguments.Add("mapreduce.job.name=$JobName")
    $arguments.Add("-D")
    $arguments.Add("mapreduce.job.reduces=$Reducers")
    $arguments.Add("-D")
    $arguments.Add("mapreduce.job.user.classpath.first=true")
    $arguments.Add("-files")
    $arguments.Add($distributedFiles)
    if ($UseChurnPartitioner) {
        $arguments.Add("-libjars")
        $arguments.Add((ConvertTo-FileUri $partitionerJar))
        $arguments.Add("-partitioner")
        $arguments.Add("com.customerchurn.hadoop.ChurnPartitioner")
    }
    foreach ($name in ($Environment.Keys | Sort-Object)) {
        $arguments.Add("-cmdenv")
        $arguments.Add("$name=$($Environment[$name])")
    }
    foreach ($inputPath in $Inputs) {
        $arguments.Add("-input")
        $arguments.Add($inputPath)
    }
    $arguments.Add("-output")
    $arguments.Add($Output)
    $arguments.Add("-mapper")
    $arguments.Add($Mapper)
    if ($Combiner) {
        $arguments.Add("-combiner")
        $arguments.Add($Combiner)
    }
    $arguments.Add("-reducer")
    $arguments.Add($Reducer)

    $javaArguments = [System.Collections.Generic.List[string]]::new()
    $javaArguments.Add("-Xms64m")
    $javaArguments.Add("-Xmx${HadoopDriverHeapMb}m")
    $javaArguments.Add("-Dhadoop.home.dir=$hadoopHome")
    $javaArguments.Add("-Djava.library.path=$(Join-Path $hadoopHome 'bin')")
    $javaArguments.Add("-cp")
    $javaArguments.Add($hadoopClasspath)
    $javaArguments.Add("org.apache.hadoop.util.RunJar")
    foreach ($argument in $arguments) {
        $javaArguments.Add($argument)
    }
    & java @javaArguments
    if ($LASTEXITCODE -ne 0) {
        throw "Hadoop Streaming job failed: $JobName"
    }
    if (-not (Test-HdfsPath (Join-HdfsPath $Output "_SUCCESS"))) {
        throw "Hadoop job completed without _SUCCESS: $JobName"
    }
}

if ($C1Reducers -lt 3 -or $C2Reducers -lt 3) {
    throw "Concept 1 requires at least three reducers for C1 and C2"
}
if ($HadoopDriverHeapMb -lt 128) {
    throw "HadoopDriverHeapMb must be at least 128 MB"
}
if (-not (Get-Command hdfs -ErrorAction SilentlyContinue)) {
    throw "hdfs command is not available"
}
if (-not (Get-Command $PythonCommand -ErrorAction SilentlyContinue)) {
    throw "Python worker command is not available: $PythonCommand"
}
if (-not (Get-Command java -ErrorAction SilentlyContinue)) {
    throw "java command is not available"
}

$defaultFileSystem = (& hdfs getconf -confKey fs.defaultFS 2>&1 | Out-String).Trim()
if ($LASTEXITCODE -ne 0) {
    throw "Unable to read fs.defaultFS from Hadoop configuration: $defaultFileSystem"
}
if (
    -not $defaultFileSystem.StartsWith("hdfs://", [System.StringComparison]::OrdinalIgnoreCase) `
    -and -not $defaultFileSystem.StartsWith("viewfs://", [System.StringComparison]::OrdinalIgnoreCase)
) {
    throw (
        "Concept 1 requires a real HDFS filesystem. " +
        "Current fs.defaultFS is '$defaultFileSystem'. Set HADOOP_CONF_DIR to the cluster configuration."
    )
}

$hdfsCommand = Get-Command hdfs -ErrorAction Stop
$hadoopHome = if ($env:HADOOP_HOME) {
    [System.IO.Path]::GetFullPath($env:HADOOP_HOME)
} else {
    [System.IO.Path]::GetFullPath(
        (Join-Path (Split-Path $hdfsCommand.Source -Parent) "..")
    )
}
if (-not $StreamingJar) {
    $StreamingJar = Join-Path $hadoopHome "share/hadoop/tools/lib/hadoop-streaming-3.3.6.jar"
}
$StreamingJar = [System.IO.Path]::GetFullPath($StreamingJar)
if (-not (Test-Path -LiteralPath $StreamingJar)) {
    throw "Hadoop Streaming JAR is missing: $StreamingJar"
}
$hadoopConf = if ($env:HADOOP_CONF_DIR) {
    [System.IO.Path]::GetFullPath($env:HADOOP_CONF_DIR)
} else {
    Join-Path $hadoopHome "etc/hadoop"
}
$hadoopClasspath = @(
    $hadoopConf,
    (Join-Path $hadoopHome "share/hadoop/common/*"),
    (Join-Path $hadoopHome "share/hadoop/common/lib/*"),
    (Join-Path $hadoopHome "share/hadoop/hdfs/*"),
    (Join-Path $hadoopHome "share/hadoop/hdfs/lib/*"),
    (Join-Path $hadoopHome "share/hadoop/mapreduce/*"),
    (Join-Path $hadoopHome "share/hadoop/mapreduce/lib/*"),
    (Join-Path $hadoopHome "share/hadoop/yarn/*"),
    (Join-Path $hadoopHome "share/hadoop/yarn/lib/*"),
    (Join-Path $hadoopHome "share/hadoop/tools/lib/*")
) -join [System.IO.Path]::PathSeparator

if (-not $HdfsModuleASuccessPath) {
    $moduleARoot = Get-HdfsParentPath (Get-HdfsParentPath $HdfsTrainPath)
    $HdfsModuleASuccessPath = Join-HdfsPath $moduleARoot "_SUCCESS"
}

foreach ($requiredPath in @($HdfsTrainPath, $HdfsBatchPath, $HdfsModuleASuccessPath)) {
    if (-not (Test-HdfsPath $requiredPath)) {
        throw "Required committed Module A path is missing: $requiredPath"
    }
}
foreach ($csvPath in @($HdfsTrainPath, $HdfsBatchPath)) {
    & hdfs dfs -test -f $csvPath
    if ($LASTEXITCODE -ne 0) {
        throw "Concept 1 expects a committed CSV file path, not a directory: $csvPath"
    }
}
foreach ($newPath in @($HdfsModelDirectory, $HdfsRunDirectory)) {
    if (Test-HdfsPath $newPath) {
        throw "Refusing to overwrite HDFS output: $newPath"
    }
}

$runWorkDirectory = Join-Path (
    [System.IO.Path]::GetFullPath((Join-Path $repositoryRoot $LocalWorkDirectory))
) $PredictionRunId
if (Test-Path -LiteralPath $runWorkDirectory) {
    throw "Local Hadoop work directory already exists: $runWorkDirectory"
}
New-Item -ItemType Directory -Path $runWorkDirectory | Out-Null

$localTrainPath = Join-Path $runWorkDirectory "train.csv"
$localModelDirectory = Join-Path $runWorkDirectory "model"
$bundlePath = Join-Path $runWorkDirectory "huy_hadoop_bundle.zip"
$modelArtifactPath = Join-Path $localModelDirectory "churn_pipeline.joblib"
$partitionerJar = Join-Path $runWorkDirectory "churn-partitioner.jar"
$processedAt = [DateTimeOffset]::UtcNow.ToString("o")
$stageSuffix = "$PredictionRunId-$([guid]::NewGuid().ToString('N'))"
$hdfsModelStaging = "$HdfsModelDirectory.__staging__$stageSuffix"
$hdfsRunStaging = "$HdfsRunDirectory.__staging__$stageSuffix"

try {
    Invoke-Hdfs -get -f $HdfsTrainPath $localTrainPath

    & $PythonCommand -m src.module_b.training.train `
        --input $localTrainPath `
        --output-dir $localModelDirectory `
        --training-run-id $TrainingRunId `
        --model-version $ModelVersion `
        --config (Join-Path $repositoryRoot $TrainingConfig)
    if ($LASTEXITCODE -ne 0) {
        throw "Module B training failed"
    }
    foreach ($requiredModelFile in @(
        "churn_pipeline.joblib",
        "model_manifest.json",
        "metrics.json",
        "_SUCCESS"
    )) {
        if (-not (Test-Path -LiteralPath (Join-Path $localModelDirectory $requiredModelFile))) {
            throw "Module B output is incomplete: $requiredModelFile"
        }
    }

    $modelManifest = Get-Content -Raw -LiteralPath (
        Join-Path $localModelDirectory "model_manifest.json"
    ) | ConvertFrom-Json
    if ($modelManifest.modelVersion -ne $ModelVersion) {
        throw "Published modelVersion does not match the requested version"
    }
    $threshold = [double]$modelManifest.threshold

    Put-LocalDirectory $localModelDirectory $hdfsModelStaging
    Invoke-Hdfs -mkdir -p (Get-HdfsParentPath $HdfsModelDirectory)
    Invoke-Hdfs -mv $hdfsModelStaging $HdfsModelDirectory

    Compress-Archive -Path (Join-Path $repositoryRoot "src") `
        -DestinationPath $bundlePath -CompressionLevel Fastest
    $builtPartitioner = & (Join-Path $repositoryRoot "scripts/build_hadoop_partitioner.ps1") `
        -OutputJar $partitionerJar
    if ($LASTEXITCODE -ne 0 -or -not (Test-Path -LiteralPath $partitionerJar)) {
        throw "Unable to build the Hadoop partitioner: $builtPartitioner"
    }

    $batchColumns = @(
        "customerID", "SeniorCitizen", "tenure", "MonthlyCharges", "TotalCharges",
        "gender", "Partner", "Dependents", "PhoneService", "MultipleLines",
        "InternetService", "OnlineSecurity", "OnlineBackup", "DeviceProtection",
        "TechSupport", "StreamingTV", "StreamingMovies", "Contract",
        "PaperlessBilling", "PaymentMethod"
    )
    if (-not $BatchWithoutActual) {
        $batchColumns += "Churn"
    }
    $batchHeader = $batchColumns -join ","
    $detailHeader = @(
        "runId", "modelVersion", "processedAt", "sourceFile", "customerID",
        "probability", "prediction", "riskLevel", "actual", "Contract",
        "InternetService", "PaymentMethod", "tenure", "jobId", "inputPath",
        "featureSnapshot"
    ) -join ","
    $actualBatchHeader = (& hdfs dfs -cat $HdfsBatchPath | Select-Object -First 1)
    if (-not $actualBatchHeader) {
        throw "HDFS batch CSV is empty: $HdfsBatchPath"
    }
    if ($actualBatchHeader.Trim() -ne $batchHeader) {
        throw (
            "HDFS batch header does not match the prediction contract. " +
            "Expected '$batchHeader', got '$($actualBatchHeader.Trim())'"
        )
    }

    $hdfsModuleCRoot = Join-HdfsPath $hdfsRunStaging "module-c"
    $hdfsStreamingRoot = Join-HdfsPath $hdfsModuleCRoot ".streaming"
    Invoke-Hdfs -mkdir -p $hdfsStreamingRoot

    $workerEnvironment = @{
        "PYTHONPATH" = [System.IO.Path]::GetFileName($bundlePath)
        "MODEL_ARTIFACT" = [System.IO.Path]::GetFileName($modelArtifactPath)
        "MODEL_VERSION" = $ModelVersion
        "RUN_ID" = $PredictionRunId
        "PROCESSED_AT" = $processedAt
        "OPENBLAS_NUM_THREADS" = "1"
        "OMP_NUM_THREADS" = "1"
        "MKL_NUM_THREADS" = "1"
    }

    $c1TaggedHdfs = Join-HdfsPath $hdfsStreamingRoot "c1-tagged"
    $c1Environment = $workerEnvironment.Clone()
    $c1Environment["BATCH_HEADER"] = $batchHeader
    $c1Environment["INPUT_PATH"] = $HdfsBatchPath
    $c1Environment["SOURCE_FILE"] = ($HdfsBatchPath.TrimEnd("/") -split "/")[-1]
    Invoke-StreamingJob `
        -JobName "JT-C1-$PredictionRunId" `
        -Inputs @($HdfsBatchPath) `
        -Output $c1TaggedHdfs `
        -Mapper "$PythonCommand -m src.module_c.hadoop.c1_mapper" `
        -Reducer "$PythonCommand -m src.module_c.hadoop.c1_reducer" `
        -Combiner "" `
        -Reducers $C1Reducers `
        -Environment $c1Environment `
        -UseChurnPartitioner

    $c1TaggedLocal = Join-Path $runWorkDirectory "c1-tagged.txt"
    $c1LocalOutput = Join-Path $runWorkDirectory "c1-output"
    Invoke-Hdfs -getmerge $c1TaggedHdfs $c1TaggedLocal
    & $PythonCommand -m src.module_c.hadoop.postprocess c1 `
        --tagged $c1TaggedLocal `
        --output-dir $c1LocalOutput `
        --run-id $PredictionRunId `
        --model-version $ModelVersion `
        --threshold $threshold `
        --input-path $HdfsBatchPath `
        --model-path (Join-HdfsPath $HdfsModelDirectory "churn_pipeline.joblib")
    if ($LASTEXITCODE -ne 0) { throw "JT-C1 postprocess failed" }
    $hdfsC1Output = Join-HdfsPath $hdfsModuleCRoot "stage/scored"
    Put-LocalDirectory $c1LocalOutput $hdfsC1Output

    $c2TaggedHdfs = Join-HdfsPath $hdfsStreamingRoot "c2-tagged"
    $c2Environment = $workerEnvironment.Clone()
    $c2Environment["DETAIL_HEADER"] = $detailHeader
    Invoke-StreamingJob `
        -JobName "JT-C2-$PredictionRunId" `
        -Inputs @((Join-HdfsPath $hdfsC1Output "scored_detail.csv")) `
        -Output $c2TaggedHdfs `
        -Mapper "$PythonCommand -m src.module_c.hadoop.c2_mapper" `
        -Reducer "$PythonCommand -m src.module_c.hadoop.c2_reducer" `
        -Combiner "$PythonCommand -m src.module_c.hadoop.c2_combiner" `
        -Reducers $C2Reducers `
        -Environment $c2Environment `
        -UseChurnPartitioner

    $c2TaggedLocal = Join-Path $runWorkDirectory "c2-tagged.txt"
    $c2LocalOutput = Join-Path $runWorkDirectory "c2-output"
    Invoke-Hdfs -getmerge $c2TaggedHdfs $c2TaggedLocal
    & $PythonCommand -m src.module_c.hadoop.postprocess c2 `
        --tagged $c2TaggedLocal `
        --output-dir $c2LocalOutput `
        --run-id $PredictionRunId `
        --model-version $ModelVersion `
        --threshold $threshold
    if ($LASTEXITCODE -ne 0) { throw "JT-C2 postprocess failed" }
    $hdfsC2Output = Join-HdfsPath $hdfsModuleCRoot "details"
    Put-LocalDirectory $c2LocalOutput $hdfsC2Output

    $c3TaggedHdfs = Join-HdfsPath $hdfsStreamingRoot "c3-tagged"
    Invoke-StreamingJob `
        -JobName "JT-C3-$PredictionRunId" `
        -Inputs @(
            (Join-HdfsPath $hdfsC1Output "manifest.ndjson"),
            (Join-HdfsPath $hdfsC2Output "manifest.ndjson")
        ) `
        -Output $c3TaggedHdfs `
        -Mapper "$PythonCommand -m src.module_c.hadoop.c3_mapper" `
        -Reducer "$PythonCommand -m src.module_c.hadoop.c3_reducer" `
        -Combiner "" `
        -Reducers 1 `
        -Environment $workerEnvironment

    $c3TaggedLocal = Join-Path $runWorkDirectory "c3-tagged.txt"
    $c3LocalOutput = Join-Path $runWorkDirectory "c3-output"
    Invoke-Hdfs -getmerge $c3TaggedHdfs $c3TaggedLocal
    & $PythonCommand -m src.module_c.hadoop.postprocess c3 `
        --tagged $c3TaggedLocal `
        --output-dir $c3LocalOutput `
        --run-id $PredictionRunId
    if ($LASTEXITCODE -ne 0) { throw "JT-C3 postprocess failed" }
    $hdfsSummaryOutput = Join-HdfsPath $hdfsModuleCRoot "summary"
    Put-LocalDirectory $c3LocalOutput $hdfsSummaryOutput
    Invoke-Hdfs -cp `
        (Join-HdfsPath $hdfsC2Output "classification_counts.json") `
        $hdfsSummaryOutput
    Invoke-Hdfs -cp `
        (Join-HdfsPath $hdfsC2Output "risk_summary.json") `
        $hdfsSummaryOutput

    $hdfsRejectedOutput = Join-HdfsPath $hdfsModuleCRoot "rejected"
    Invoke-Hdfs -mkdir -p $hdfsRejectedOutput
    Invoke-Hdfs -cp `
        (Join-HdfsPath $hdfsC1Output "prediction_rejected.csv") `
        $hdfsRejectedOutput

    Invoke-Hdfs -rm -r -skipTrash $hdfsStreamingRoot
    Invoke-Hdfs -touchz (Join-HdfsPath $hdfsModuleCRoot "_SUCCESS")

    $requiredRunFiles = @(
        "stage/scored/_SUCCESS",
        "details/_SUCCESS",
        "summary/_SUCCESS",
        "summary/prediction_summary.json",
        "rejected/prediction_rejected.csv",
        "_SUCCESS"
    )
    foreach ($relativePath in $requiredRunFiles) {
        $requiredOutput = Join-HdfsPath $hdfsModuleCRoot $relativePath
        if (-not (Test-HdfsPath $requiredOutput)) {
            throw "Module C HDFS output is incomplete: $requiredOutput"
        }
    }

    Invoke-Hdfs -mkdir -p (Get-HdfsParentPath $HdfsRunDirectory)
    Invoke-Hdfs -mv $hdfsModuleCRoot $HdfsRunDirectory
    & hdfs dfs -rmdir $hdfsRunStaging

    Write-Output "MODEL_PUBLISHED=$HdfsModelDirectory"
    Write-Output "RUN_PUBLISHED=$HdfsRunDirectory"
    Write-Output "RUN_ID=$PredictionRunId"
    Write-Output "MODEL_VERSION=$ModelVersion"
    Write-Output "THRESHOLD=$threshold"
}
catch {
    foreach ($stagingPath in @($hdfsModelStaging, $hdfsRunStaging)) {
        if (Test-HdfsPath $stagingPath) {
            & hdfs dfs -rm -r -skipTrash $stagingPath | Out-Null
        }
    }
    throw
}
