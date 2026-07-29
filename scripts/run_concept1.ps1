param(
    [Parameter(Mandatory = $true)][string]$InputCsv,
    [Parameter(Mandatory = $true)][string]$RunId,
    [Parameter(Mandatory = $true)][string]$TrainingRunId,
    [Parameter(Mandatory = $true)][string]$ModelVersion,
    [string]$HdfsRoot = "/customer-churn",
    [string]$Distro = "",
    [int]$TestPercentage = 20,
    [switch]$InitializeHdfsIfEmpty
)

$ErrorActionPreference = "Stop"
$repoRoot = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
$inputPath = (Resolve-Path -LiteralPath $InputCsv).Path
. (Join-Path $repoRoot "scripts/hadoop/wsl_common.ps1")
$resolvedDistro = Resolve-WslDistroName $Distro

function Invoke-RepositoryWslScript {
    param(
        [Parameter(Mandatory = $true)][string]$RelativePath,
        [string[]]$Arguments = @()
    )
    $windowsScript = (Resolve-Path (Join-Path $repoRoot $RelativePath)).Path
    $wslScript = ConvertTo-WslPath $windowsScript $resolvedDistro
    Invoke-WslBashScript $resolvedDistro $wslScript $Arguments
}

$configureArguments = @()
if ($InitializeHdfsIfEmpty) {
    $configureArguments += "--initialize-if-empty"
}
Invoke-RepositoryWslScript "scripts/hadoop/configure_single_node.sh" $configureArguments
Invoke-RepositoryWslScript "scripts/hadoop/bootstrap_hadoop_python.sh"
Invoke-RepositoryWslScript "scripts/hadoop/ensure_hadoop.sh"

& (Join-Path $repoRoot "scripts/hadoop/run_module_a.ps1") `
    -InputCsv $inputPath `
    -RunId $RunId `
    -HdfsRoot $HdfsRoot `
    -TestPercentage $TestPercentage `
    -Distro $resolvedDistro `
    -RepoRoot $repoRoot

& (Join-Path $repoRoot "scripts/hadoop/run_module_bc.ps1") `
    -RunId $RunId `
    -TrainingRunId $TrainingRunId `
    -ModelVersion $ModelVersion `
    -HdfsRoot $HdfsRoot `
    -Distro $resolvedDistro `
    -RepoRoot $repoRoot

& (Join-Path $repoRoot "scripts/hadoop/run_module_d.ps1") `
    -InputHdfs "$HdfsRoot/runs/$RunId/module-c/details/prediction_detail.csv" `
    -RunId $RunId `
    -ModelVersion $ModelVersion `
    -HdfsRoot $HdfsRoot `
    -Distro $resolvedDistro `
    -RepoRoot $repoRoot

Invoke-RepositoryWslScript "scripts/hadoop/verify_concept1.sh" @(
    "--run-id", $RunId,
    "--model-version", $ModelVersion,
    "--hdfs-root", $HdfsRoot
)

Write-Output "CONCEPT1_HADOOP_SUCCESS"
Write-Output "RUN=$HdfsRoot/runs/$RunId"
Write-Output "MODEL=$HdfsRoot/models/$ModelVersion"
Write-Output "DISTRO=$resolvedDistro"
