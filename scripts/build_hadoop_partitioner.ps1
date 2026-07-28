param(
    [string]$OutputJar = "build/hadoop/churn-partitioner.jar"
)

$ErrorActionPreference = "Stop"
$repositoryRoot = [System.IO.Path]::GetFullPath((Join-Path $PSScriptRoot ".."))
$sourcePath = Join-Path $repositoryRoot "hadoop/src/com/customerchurn/hadoop/ChurnPartitioner.java"
$outputPath = if ([System.IO.Path]::IsPathRooted($OutputJar)) {
    [System.IO.Path]::GetFullPath($OutputJar)
} else {
    [System.IO.Path]::GetFullPath((Join-Path $repositoryRoot $OutputJar))
}
$classesPath = Join-Path ([System.IO.Path]::GetDirectoryName($outputPath)) "partitioner-classes"

if (-not (Test-Path -LiteralPath $sourcePath)) {
    throw "Partitioner source is missing: $sourcePath"
}

New-Item -ItemType Directory -Force -Path $classesPath | Out-Null
$hadoopCommand = Get-Command hdfs -ErrorAction Stop
$hadoopHome = if ($env:HADOOP_HOME) {
    [System.IO.Path]::GetFullPath($env:HADOOP_HOME)
} else {
    [System.IO.Path]::GetFullPath((Join-Path (Split-Path $hadoopCommand.Source -Parent) ".."))
}
$classpathEntries = @(
    (Join-Path $hadoopHome "share/hadoop/common/*"),
    (Join-Path $hadoopHome "share/hadoop/common/lib/*"),
    (Join-Path $hadoopHome "share/hadoop/mapreduce/*"),
    (Join-Path $hadoopHome "share/hadoop/mapreduce/lib/*")
)
$classpath = $classpathEntries -join [System.IO.Path]::PathSeparator

& javac -encoding UTF-8 -cp $classpath -d $classesPath $sourcePath
if ($LASTEXITCODE -ne 0) {
    throw "Unable to compile ChurnPartitioner.java"
}

New-Item -ItemType Directory -Force -Path ([System.IO.Path]::GetDirectoryName($outputPath)) | Out-Null
& jar --create --file $outputPath -C $classesPath .
if ($LASTEXITCODE -ne 0) {
    throw "Unable to package churn-partitioner.jar"
}

Write-Output $outputPath
