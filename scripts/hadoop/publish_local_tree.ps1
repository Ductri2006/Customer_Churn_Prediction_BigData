param(
    [Parameter(Mandatory = $true)][string]$LocalRoot,
    [Parameter(Mandatory = $true)][string]$HdfsDestination,
    [string]$Distro = "Ubuntu-22.04"
)

$ErrorActionPreference = "Stop"
$localPath = (Resolve-Path $LocalRoot).Path
$scriptPath = (Resolve-Path (Join-Path $PSScriptRoot "publish_local_tree.sh")).Path
$wslLocal = (& wsl.exe -d $Distro -- wslpath -a $localPath).Trim()
$wslScript = (& wsl.exe -d $Distro -- wslpath -a $scriptPath).Trim()
& wsl.exe -d $Distro -- bash $wslScript --local-root $wslLocal --hdfs-destination $HdfsDestination
if ($LASTEXITCODE -ne 0) { throw "Publish local tree that bai voi exit code $LASTEXITCODE" }
