param(
    [string]$BindIp = "127.0.0.1",
    [int]$Port = 27017,
    [string]$RepoRoot = ""
)

$ErrorActionPreference = "Stop"
if ($Port -lt 1 -or $Port -gt 65535) {
    throw "MongoDB port phai tu 1 den 65535"
}
if (-not $RepoRoot) {
    $RepoRoot = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
}

function Test-MongoListener {
    return $null -ne (
        Get-NetTCPConnection -LocalPort $Port -State Listen -ErrorAction SilentlyContinue |
        Select-Object -First 1
    )
}

if (Test-MongoListener) {
    Write-Output "MONGODB_READY=mongodb://${BindIp}:$Port"
    exit 0
}

$service = Get-Service -Name "MongoDB" -ErrorAction SilentlyContinue
if ($service) {
    try {
        Start-Service -Name $service.Name -ErrorAction Stop
        for ($attempt = 0; $attempt -lt 15 -and -not (Test-MongoListener); $attempt++) {
            Start-Sleep -Seconds 1
        }
    } catch {
        Write-Warning "Khong co quyen start Windows MongoDB service; dung user-mode mongod."
    }
}

if (Test-MongoListener) {
    Write-Output "MONGODB_READY=mongodb://${BindIp}:$Port"
    exit 0
}

$mongod = Get-ChildItem "C:\Program Files\MongoDB\Server" `
    -Recurse -Filter "mongod.exe" -File -ErrorAction SilentlyContinue |
    Sort-Object FullName -Descending |
    Select-Object -First 1
if (-not $mongod) {
    throw "Khong tim thay mongod.exe. Hay cai MongoDB Community Server."
}

$runtimeRoot = Join-Path $RepoRoot ".runtime\mongodb"
$dataPath = Join-Path $runtimeRoot "data"
$logPath = Join-Path $runtimeRoot "mongod.log"
New-Item -ItemType Directory -Force -Path $dataPath | Out-Null

$arguments = @(
    "--dbpath", $dataPath,
    "--bind_ip", $BindIp,
    "--port", [string]$Port,
    "--logpath", $logPath,
    "--logappend",
    "--wiredTigerCacheSizeGB", "0.25"
)
$process = Start-Process `
    -FilePath $mongod.FullName `
    -ArgumentList $arguments `
    -WindowStyle Hidden `
    -PassThru

for ($attempt = 0; $attempt -lt 30 -and -not (Test-MongoListener); $attempt++) {
    if ($process.HasExited) {
        $tail = Get-Content -LiteralPath $logPath -Tail 30 -ErrorAction SilentlyContinue
        throw "mongod dung som voi exit code $($process.ExitCode).`n$($tail -join "`n")"
    }
    Start-Sleep -Seconds 1
}
if (-not (Test-MongoListener)) {
    throw "MongoDB khong lang nghe tai ${BindIp}:$Port sau 30 giay."
}

Write-Output "MONGODB_READY=mongodb://${BindIp}:$Port"
Write-Output "MONGODB_PID=$($process.Id)"
Write-Output "MONGODB_DATA=$dataPath"
