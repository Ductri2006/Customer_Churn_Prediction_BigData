param(
    [Parameter(Mandatory = $true)][string]$InputCsv,
    [Parameter(Mandatory = $true)][string]$RunId,
    [string]$HdfsRoot = "/customer-churn",
    [int]$TestPercentage = 20,
    [string]$Distro = "",
    [string]$RepoRoot = ""
)

$ErrorActionPreference = "Stop"
. (Join-Path $PSScriptRoot "wsl_common.ps1")
$resolvedDistro = Resolve-WslDistroName $Distro
$inputPath = (Resolve-Path $InputCsv).Path
if (-not $RepoRoot) {
    $RepoRoot = (Resolve-Path (Join-Path $PSScriptRoot "..\..")).Path
}
$repoPath = (Resolve-Path $RepoRoot).Path
$scriptPath = (Resolve-Path (Join-Path $PSScriptRoot "run_module_a.sh")).Path
$wslInput = ConvertTo-WslPath $inputPath $resolvedDistro
$wslRepo = ConvertTo-WslPath $repoPath $resolvedDistro
$wslScript = ConvertTo-WslPath $scriptPath $resolvedDistro
Invoke-WslBashScript $resolvedDistro $wslScript @(
    "--input", $wslInput,
    "--run-id", $RunId,
    "--hdfs-root", $HdfsRoot,
    "--test-percentage", [string]$TestPercentage,
    "--repo-root", $wslRepo
)
