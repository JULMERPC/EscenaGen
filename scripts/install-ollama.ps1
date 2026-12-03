param([string]$Model = "qwen2.5:3b-instruct-q4_K_M", [switch]$SkipPull)
$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $PSScriptRoot
$Python = Join-Path $Root "backend\.venv\Scripts\python.exe"
$Ollama = Join-Path $Root "tools\ollama\ollama.exe"
New-Item -ItemType Directory -Force -Path (Join-Path $Root "logs") | Out-Null
if (-not (Test-Path $Ollama)) {
    & $Python (Join-Path $PSScriptRoot "prepare_ollama.py")
    if ($LASTEXITCODE -ne 0) { throw "Ollama download or extraction failed" }
}
& (Join-Path $PSScriptRoot "start-ollama.ps1")
if (-not $SkipPull) {
    & $Ollama pull $Model
    if ($LASTEXITCODE -ne 0) { throw "Model download failed. Run this script again to resume." }
    Set-Content -LiteralPath (Join-Path $Root "logs\ollama-install.done") -Value $Model
}
