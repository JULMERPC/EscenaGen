param(
    [int]$Port = 8100
)

$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $PSScriptRoot
$Python = Join-Path $Root "backend\.venv\Scripts\python.exe"

if (-not (Test-Path $Python)) {
    throw "Venv not found. Run .\scripts\setup.ps1 first."
}

Write-Host "== Running backend tests =="
Push-Location $Root
try {
    Write-Host "== Checking service process ownership =="
    & (Join-Path $PSScriptRoot 'test-service-processes.ps1')
    & $Python -m pytest backend/tests -q
    if ($LASTEXITCODE -ne 0) { throw "pytest failed" }

    Write-Host "== Checking API health =="
    $health = Invoke-RestMethod -Uri "http://127.0.0.1:$Port/api/health" -TimeoutSec 5
    if ($health.status -ne "ok") { throw "API health check failed" }
    if (-not $health.ffmpeg) { throw "FFmpeg is not available" }
    Write-Host "Health OK: ffmpeg=$($health.ffmpeg), data_dir=$($health.data_dir)"
} finally {
    Pop-Location
}
