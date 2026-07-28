param(
    [Parameter(Mandatory = $true)][string]$InputHdfs,
    [Parameter(Mandatory = $true)][string]$RunId,
    [Parameter(Mandatory = $true)][string]$ModelVersion,
    [string]$HdfsRoot = "/customer-churn",
    [string]$Distro = "Ubuntu-22.04",
    [string]$RepoRoot = ""
)

$ErrorActionPreference = "Stop"
if (-not $RepoRoot) {
    $RepoRoot = (Resolve-Path (Join-Path $PSScriptRoot "..\..")).Path
}
$repoPath = (Resolve-Path $RepoRoot).Path
$scriptPath = (Resolve-Path (Join-Path $PSScriptRoot "run_module_d.sh")).Path
$wslRepo = (& wsl.exe -d $Distro -- wslpath -a $repoPath).Trim()
$wslScript = (& wsl.exe -d $Distro -- wslpath -a $scriptPath).Trim()
if ($LASTEXITCODE -ne 0 -or -not $wslRepo -or -not $wslScript) {
    throw "Khong doi duoc duong dan Windows sang WSL"
}

& wsl.exe -d $Distro -- bash $wslScript `
    --input-hdfs $InputHdfs `
    --run-id $RunId `
    --model-version $ModelVersion `
    --hdfs-root $HdfsRoot `
    --repo-root $wslRepo
if ($LASTEXITCODE -ne 0) {
    throw "run_module_d.sh that bai voi exit code $LASTEXITCODE"
}
