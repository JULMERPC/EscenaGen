param(
    [int]$Port = 8100
)

$Root = Split-Path -Parent $PSScriptRoot
$PidFile = Join-Path $Root "logs\backend.pid"
$RootPath = (Resolve-Path $Root).Path

function Test-Ours([int]$ProcessId) {
    $info = Get-CimInstance Win32_Process -Filter "ProcessId=$ProcessId" -ErrorAction SilentlyContinue
    if (-not $info) { return $false }
    $command = [string]$info.CommandLine
    $exePath = [string]$info.ExecutablePath
    if ($exePath -and $exePath.StartsWith($RootPath + [IO.Path]::DirectorySeparatorChar, [System.StringComparison]::OrdinalIgnoreCase)) { return $true }
    # uv's venv launcher starts the base interpreter on C:. Verify its parent.
    if ($command -match "backend\.main:app" -and $info.ParentProcessId) {
        $parent = Get-CimInstance Win32_Process -Filter "ProcessId=$($info.ParentProcessId)" -ErrorAction SilentlyContinue
        $expectedLauncher = Join-Path $RootPath "backend\.venv\Scripts\python.exe"
        if ($parent.ExecutablePath -eq $expectedLauncher) { return $true }
    }
    return $false
}

function Stop-Tree([int]$ProcessId) {
    $children = Get-CimInstance Win32_Process -Filter "ParentProcessId=$ProcessId" -ErrorAction SilentlyContinue
    foreach ($child in $children) {
        if (Test-Ours $child.ProcessId) { Stop-Tree ([int]$child.ProcessId) }
    }
    if (Test-Ours $ProcessId) {
        Stop-Process -Id $ProcessId -Force -ErrorAction SilentlyContinue
        Write-Host "Stopped PID $ProcessId"
    }
}

$stopped = $false

if (Test-Path $PidFile) {
    $savedPid = Get-Content $PidFile -ErrorAction SilentlyContinue
    if ($savedPid -and (Get-Process -Id $savedPid -ErrorAction SilentlyContinue)) {
        Stop-Tree ([int]$savedPid)
        $stopped = $true
    }
    Remove-Item $PidFile -Force -ErrorAction SilentlyContinue
}

$conn = Get-NetTCPConnection -LocalPort $Port -State Listen -ErrorAction SilentlyContinue |
    Select-Object -First 1
if ($conn -and (Test-Ours ([int]$conn.OwningProcess))) {
    Stop-Tree ([int]$conn.OwningProcess)
    $stopped = $true
}

if (-not $stopped) {
    Write-Host "No AI Recap backend process found."
}
