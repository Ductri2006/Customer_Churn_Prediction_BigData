param(
    [Parameter(Mandatory = $true)][string]$InputHdfs,
    [Parameter(Mandatory = $true)][string]$RunId,
    [Parameter(Mandatory = $true)][string]$ModelVersion,
    [string]$HdfsRoot = "/customer-churn",
    [string]$Distro = "",
    [string]$RepoRoot = ""
)

$ErrorActionPreference = "Stop"
. (Join-Path $PSScriptRoot "wsl_common.ps1")
$resolvedDistro = Resolve-WslDistroName $Distro
if (-not $RepoRoot) {
    $RepoRoot = (Resolve-Path (Join-Path $PSScriptRoot "..\..")).Path
}
$repoPath = (Resolve-Path $RepoRoot).Path
$scriptPath = (Resolve-Path (Join-Path $PSScriptRoot "run_module_d.sh")).Path
$wslRepo = ConvertTo-WslPath $repoPath $resolvedDistro
$wslScript = ConvertTo-WslPath $scriptPath $resolvedDistro
Invoke-WslBashScript $resolvedDistro $wslScript @(
    "--input-hdfs", $InputHdfs,
    "--run-id", $RunId,
    "--model-version", $ModelVersion,
    "--hdfs-root", $HdfsRoot,
    "--repo-root", $wslRepo
)
