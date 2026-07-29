param(
    [string]$Distro = "",
    [switch]$CheckOnly
)

$ErrorActionPreference = "Stop"
. (Join-Path $PSScriptRoot "wsl_common.ps1")
$resolvedDistro = Resolve-WslDistroName $Distro
$scriptPath = (Resolve-Path (Join-Path $PSScriptRoot "ensure_hadoop.sh")).Path
$wslScriptPath = ConvertTo-WslPath $scriptPath $resolvedDistro

$arguments = @()
if ($CheckOnly) {
    $arguments += "--check-only"
}

Invoke-WslBashScript $resolvedDistro $wslScriptPath $arguments
