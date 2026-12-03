param(
    [int]$Port = 8100
)

$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $PSScriptRoot
$Python = Join-Path $Root "backend\.venv\Scripts\python.exe"
$LogDir = Join-Path $Root "logs"
New-Item -ItemType Directory -Force -Path $LogDir | Out-Null
$PidFile = Join-Path $LogDir "backend.pid"
$OutLog = Join-Path $LogDir "backend.out.log"
$ErrLog = Join-Path $LogDir "backend.err.log"
if (Test-Path (Join-Path $Root "tools\ollama\ollama.exe")) {
    & (Join-Path $PSScriptRoot "start-ollama.ps1")
}
if (Test-Path (Join-Path $Root 'assets\voices\mi_voz\profile.json')) {
    try { & (Join-Path $PSScriptRoot 'start-qwen-tts.ps1') }
    catch { Write-Warning "La voz personal no pudo iniciar: $($_.Exception.Message)" }
}

if (-not (Test-Path $Python)) {
    throw "Venv not found. Run .\scripts\setup.ps1 first."
}

function Get-ListenerPid([int]$PortNumber) {
    $conn = Get-NetTCPConnection -LocalPort $PortNumber -State Listen -ErrorAction SilentlyContinue |
        Select-Object -First 1
    if ($conn) { return [int]$conn.OwningProcess }
    return $null
}

$listener = Get-ListenerPid $Port
if ($listener) {
    try {
        $health = Invoke-RestMethod -Uri "http://127.0.0.1:$Port/api/health" -TimeoutSec 3
        if ($health.status -eq "ok") {
            Set-Content -Path $PidFile -Value $listener
            Write-Host "Backend already running (PID $listener) on port $Port"
            exit 0
        }
    } catch {
        throw "Port $Port is already in use by PID $listener and it is not a healthy AI Recap backend."
    }
}

if (Test-Path $OutLog) { Remove-Item $OutLog -Force -ErrorAction SilentlyContinue }
if (Test-Path $ErrLog) { Remove-Item $ErrLog -Force -ErrorAction SilentlyContinue }

# Win32_Process.Create detaches the child from this console, so the agent's
# terminal does not wait on inherited stdio handles.
$inner = '"' + $Python + '" -m uvicorn backend.main:app --host 127.0.0.1 --port ' + $Port +
    ' >> "' + $OutLog + '" 2>> "' + $ErrLog + '"'
$cmdLine = 'cmd.exe /c "' + $inner + '"'

$result = Invoke-CimMethod -ClassName Win32_Process -MethodName Create -Arguments @{
    CommandLine      = $cmdLine
    CurrentDirectory = $Root
}
if ($result.ReturnValue -ne 0) {
    throw "Failed to start backend (Win32_Process error $($result.ReturnValue))"
}

$healthy = $false
for ($i = 0; $i -lt 60; $i++) {
    Start-Sleep -Milliseconds 500
    try {
        $health = Invoke-RestMethod -Uri "http://127.0.0.1:$Port/api/health" -TimeoutSec 2
        if ($health.status -eq "ok") { $healthy = $true; break }
    } catch {
        if (Test-Path $ErrLog) {
            $errors = Get-Content $ErrLog -Tail 5 -ErrorAction SilentlyContinue
            if ($errors -match "Address already in use|Traceback") { break }
        }
    }
}

if (-not $healthy) {
    Write-Error "Backend did not become healthy. See logs/backend.err.log"
    exit 1
}

$realPid = Get-ListenerPid $Port
if (-not $realPid) { $realPid = $result.ProcessId }
Set-Content -Path $PidFile -Value $realPid

Write-Host "Backend ready: http://127.0.0.1:$Port/api/health"
Write-Host "Swagger:       http://127.0.0.1:$Port/docs"
Write-Host "PID:           $realPid"
