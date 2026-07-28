param(
    [Parameter(Mandatory = $true)][string]$InputCsv,
    [Parameter(Mandatory = $true)][string]$RunId,
    [string]$HdfsRoot = "/customer-churn",
    [int]$TestPercentage = 20,
    [string]$Distro = "Ubuntu-22.04",
    [string]$RepoRoot = ""
)

$ErrorActionPreference = "Stop"
$inputPath = (Resolve-Path $InputCsv).Path
if (-not $RepoRoot) {
    $RepoRoot = (Resolve-Path (Join-Path $PSScriptRoot "..\..")).Path
}
$repoPath = (Resolve-Path $RepoRoot).Path
$scriptPath = (Resolve-Path (Join-Path $PSScriptRoot "run_module_a.sh")).Path
$wslInput = (& wsl.exe -d $Distro -- wslpath -a $inputPath).Trim()
$wslRepo = (& wsl.exe -d $Distro -- wslpath -a $repoPath).Trim()
$wslScript = (& wsl.exe -d $Distro -- wslpath -a $scriptPath).Trim()
if ($LASTEXITCODE -ne 0 -or -not $wslInput -or -not $wslRepo -or -not $wslScript) {
    throw "Khong doi duoc duong dan Windows sang WSL"
}

& wsl.exe -d $Distro -- bash $wslScript `
    --input $wslInput `
    --run-id $RunId `
    --hdfs-root $HdfsRoot `
    --test-percentage $TestPercentage `
    --repo-root $wslRepo
if ($LASTEXITCODE -ne 0) {
    throw "run_module_a.sh that bai voi exit code $LASTEXITCODE"
}
