param(
    [int]$Port = 8100
)

$Root = Split-Path -Parent $PSScriptRoot
$PidFile = Join-Path $Root "logs\backend.pid"

Write-Host "== AI Recap Studio status =="

$pidValue = $null
if (Test-Path $PidFile) { $pidValue = Get-Content $PidFile -ErrorAction SilentlyContinue }
if ($pidValue -and (Get-Process -Id $pidValue -ErrorAction SilentlyContinue)) {
    Write-Host "Backend process : running (PID $pidValue)"
} else {
    Write-Host "Backend process : stopped"
}

try {
    $health = Invoke-RestMethod -Uri "http://127.0.0.1:$Port/api/health" -TimeoutSec 3
    Write-Host "API health      : $($health.status) (ffmpeg: $($health.ffmpeg))"
} catch {
    Write-Host "API health      : unreachable on port $Port"
}

$python = Join-Path $Root "backend\.venv\Scripts\python.exe"
if (Test-Path $python) {
    $cuda = & $python -c "import torch; print(torch.cuda.is_available())" 2>$null
    if ($LASTEXITCODE -eq 0) { Write-Host "PyTorch CUDA    : $cuda" } else { Write-Host "PyTorch         : not installed" }
} else {
    Write-Host "Venv            : missing"
}

$ollamaCmd = Get-Command ollama -ErrorAction SilentlyContinue
$ollamaPath = if ($ollamaCmd) { $ollamaCmd.Source } else { $null }
$portableOllama = Join-Path $Root "tools\ollama\ollama.exe"
if (Test-Path $portableOllama) { $ollamaPath = $portableOllama }
if (-not $ollamaPath) {
    Write-Host "Ollama          : not installed"
} else {
    $models = & $ollamaPath list 2>$null
    if ($LASTEXITCODE -eq 0) {
        Write-Host "Ollama          : running"
        $models | ForEach-Object { if ($_.Trim()) { Write-Host "  $_" } }
    } else {
        Write-Host "Ollama          : installed but server not responding"
    }
}

try {
    $gpu = nvidia-smi --query-gpu=name,memory.used,memory.total --format=csv,noheader
    Write-Host "GPU             : $gpu"
} catch {
    Write-Host "GPU             : nvidia-smi unavailable"
}

try {
    $voiceConfig = Invoke-RestMethod 'http://127.0.0.1:7861/config' -TimeoutSec 2
    $voiceReady = if ($voiceConfig -is [string]) {
        $voiceConfig -match '"api_name"\s*:\s*"run_voice_clone"'
    } else { @($voiceConfig.dependencies | ForEach-Object { $_.api_name }) -contains 'run_voice_clone' }
    if ($voiceReady) { Write-Host 'Qwen3-TTS voice : ready on localhost:7861 (CPU)' }
    else { Write-Host 'Qwen3-TTS voice : port 7861 is another service' }
} catch { Write-Host 'Qwen3-TTS voice : stopped (starts when needed)' }

$volumes = Get-Volume | Where-Object DriveLetter | ForEach-Object {
    "{0}: {1} GB free" -f $_.DriveLetter, [math]::Round($_.SizeRemaining / 1GB, 1)
}
Write-Host "Disks           : $($volumes -join ' | ')"
