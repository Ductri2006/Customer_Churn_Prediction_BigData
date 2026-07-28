param(
    [Parameter(Mandatory = $true)][string]$HdfsPath,
    [Parameter(Mandatory = $true)][string]$LocalPath,
    [string]$Distro = "Ubuntu-22.04"
)

$ErrorActionPreference = "Stop"
$fullLocal = [System.IO.Path]::GetFullPath($LocalPath)
$scriptPath = (Resolve-Path (Join-Path $PSScriptRoot "fetch_hdfs_path.sh")).Path
$wslScript = (& wsl.exe -d $Distro -- wslpath -a $scriptPath).Trim()
$wslLocal = (& wsl.exe -d $Distro -- wslpath -a $fullLocal).Trim()
& wsl.exe -d $Distro -- bash $wslScript --hdfs-path $HdfsPath --local-path $wslLocal
if ($LASTEXITCODE -ne 0) { throw "Fetch HDFS path that bai voi exit code $LASTEXITCODE" }
