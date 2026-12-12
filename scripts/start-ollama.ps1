$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $PSScriptRoot
$Ollama = Join-Path $Root "tools\ollama\ollama.exe"
New-Item -ItemType Directory -Force -Path (Join-Path $Root "logs") | Out-Null
try {
    $null = Invoke-RestMethod "http://127.0.0.1:11434/api/tags" -TimeoutSec 2
    Write-Host "Ollama already responding on localhost:11434"
    return
} catch {}
if (-not (Test-Path $Ollama)) { throw "Run scripts/install-ollama.ps1 first" }
$env:OLLAMA_HOST = "127.0.0.1:11434"
$env:OLLAMA_MODELS = Join-Path $Root "models\ollama"
$env:OLLAMA_NO_CLOUD = "1"
$env:OLLAMA_MAX_LOADED_MODELS = "1"
$env:OLLAMA_NUM_PARALLEL = "1"
$proc = Start-Process -FilePath $Ollama -ArgumentList "serve" -WorkingDirectory $Root -WindowStyle Hidden -PassThru `
    -RedirectStandardOutput (Join-Path $Root "logs\ollama.out.log") `
    -RedirectStandardError (Join-Path $Root "logs\ollama.err.log")
Set-Content -LiteralPath (Join-Path $Root "logs\ollama.pid") -Value $proc.Id
$deadline = (Get-Date).AddSeconds(60)
while ((Get-Date) -lt $deadline) {
    try {
        $null = Invoke-RestMethod "http://127.0.0.1:11434/api/tags" -TimeoutSec 2
        Write-Host "Ollama ready on localhost:11434 (automatic CPU/GPU selection; verify with ollama ps after loading a model)"
        return
    } catch { Start-Sleep -Milliseconds 500 }
    if ($proc.HasExited) { throw "Ollama exited. See logs/ollama.err.log" }
}
throw "Ollama did not respond within 60 seconds"
