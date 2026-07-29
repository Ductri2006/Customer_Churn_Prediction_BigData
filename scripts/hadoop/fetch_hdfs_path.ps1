param(
    [Parameter(Mandatory = $true)][string]$HdfsPath,
    [Parameter(Mandatory = $true)][string]$LocalPath,
    [string]$Distro = ""
)

$ErrorActionPreference = "Stop"
. (Join-Path $PSScriptRoot "wsl_common.ps1")
$resolvedDistro = Resolve-WslDistroName $Distro
$fullLocal = [System.IO.Path]::GetFullPath($LocalPath)
$scriptPath = (Resolve-Path (Join-Path $PSScriptRoot "fetch_hdfs_path.sh")).Path
$wslScript = ConvertTo-WslPath $scriptPath $resolvedDistro
$wslLocal = ConvertTo-WslPath $fullLocal $resolvedDistro
Invoke-WslBashScript $resolvedDistro $wslScript @(
    "--hdfs-path", $HdfsPath,
    "--local-path", $wslLocal
)
