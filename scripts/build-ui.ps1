param([switch]$SkipInstall)
$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $PSScriptRoot
Push-Location (Join-Path $Root "frontend")
try {
    if (-not $SkipInstall) {
        & npm ci --no-audit --no-fund
        if ($LASTEXITCODE -ne 0) { throw "Frontend dependency installation failed" }
    }
    & npm run build
    if ($LASTEXITCODE -ne 0) { throw "Frontend compilation failed" }
} finally { Pop-Location }
