param(
    [string]$Distro = "Ubuntu-22.04",
    [switch]$CheckOnly
)

$ErrorActionPreference = "Stop"
$scriptPath = (Resolve-Path (Join-Path $PSScriptRoot "ensure_hadoop.sh")).Path
$wslScriptPath = (& wsl.exe -d $Distro -- wslpath -a $scriptPath).Trim()
if ($LASTEXITCODE -ne 0 -or -not $wslScriptPath) {
    throw "Không đổi được đường dẫn Windows sang WSL: $scriptPath"
}

$arguments = @("-d", $Distro, "--", "bash", $wslScriptPath)
if ($CheckOnly) {
    $arguments += "--check-only"
}

& wsl.exe @arguments
if ($LASTEXITCODE -ne 0) {
    throw "Kiểm tra/khởi động Hadoop thất bại với exit code $LASTEXITCODE"
}
