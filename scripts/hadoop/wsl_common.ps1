function Resolve-WslDistroName {
    param([string]$RequestedDistro = "")

    $available = @(
        & wsl.exe --list --quiet |
            ForEach-Object { ($_ -replace [char]0, "").Trim() } |
            Where-Object { $_ }
    )
    if ($LASTEXITCODE -ne 0 -or $available.Count -eq 0) {
        throw "Khong tim thay WSL distribution"
    }
    if ($RequestedDistro) {
        if ($RequestedDistro -notin $available) {
            throw "WSL distro '$RequestedDistro' khong ton tai. Available: $($available -join ', ')"
        }
        return $RequestedDistro
    }
    $ubuntu = $available | Where-Object { $_ -like "Ubuntu*" } | Select-Object -First 1
    if ($ubuntu) { return $ubuntu }
    return $available[0]
}

function ConvertTo-WslPath {
    param(
        [Parameter(Mandatory = $true)][string]$WindowsPath,
        [Parameter(Mandatory = $true)][string]$Distro
    )
    $fullPath = [System.IO.Path]::GetFullPath($WindowsPath)
    if ($fullPath -match "^([A-Za-z]):\\(.*)$") {
        $drive = $Matches[1].ToLowerInvariant()
        $tail = $Matches[2].Replace("\", "/")
        return "/mnt/$drive/$tail"
    }
    $converted = (
        & wsl.exe -d $Distro -- bash -lc 'wslpath -a "$1"' -- $fullPath
    ).Trim()
    if ($LASTEXITCODE -ne 0 -or -not $converted) {
        throw "Khong doi duoc Windows path sang WSL: $WindowsPath"
    }
    return $converted
}

function Invoke-WslBashScript {
    param(
        [Parameter(Mandatory = $true)][string]$Distro,
        [Parameter(Mandatory = $true)][string]$ScriptPath,
        [string[]]$Arguments = @()
    )
    & wsl.exe -d $Distro -- bash $ScriptPath @Arguments
    if ($LASTEXITCODE -ne 0) {
        throw "WSL script that bai ($LASTEXITCODE): $ScriptPath"
    }
}
