param(
    [string]$TorchWheel = "cache\wheels\torch-2.9.1+cpu-cp312-win_amd64.whl"
)

$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $PSScriptRoot
$Python = Join-Path $Root "backend\.venv\Scripts\python.exe"
$Log = Join-Path $Root "logs\ai-install.log"
$Done = Join-Path $Root "logs\ai-install.done"
$TorchDone = Join-Path $Root "logs\torch-download.done"
$Wheel = Join-Path $Root $TorchWheel
Remove-Item $Done -ErrorAction SilentlyContinue

function Write-Log($message) {
    "$((Get-Date).ToString('HH:mm:ss')) $message" | Tee-Object -FilePath $Log -Append
}

Write-Log "waiting for torch download"
$waited = 0
while (-not (Test-Path $TorchDone)) {
    Start-Sleep -Seconds 20
    $waited += 20
    if ($waited -gt 14400) { Write-Log "timeout waiting for torch"; exit 1 }
}

Write-Log "installing local torch wheel"
Push-Location $Root
try {
    & uv pip install --python $Python $Wheel 2>&1 | Tee-Object -FilePath $Log -Append
    if ($LASTEXITCODE -ne 0) { throw "torch install failed" }

    Write-Log "installing torchvision (cpu index)"
    & uv pip install --python $Python torchvision --index-url https://download.pytorch.org/whl/cpu 2>&1 | Tee-Object -FilePath $Log -Append

    Write-Log "installing open-clip-torch and kokoro"
    & uv pip install --python $Python open-clip-torch kokoro "misaki[es]" espeakng-loader 2>&1 | Tee-Object -FilePath $Log -Append
    if ($LASTEXITCODE -ne 0) { throw "AI packages install failed" }

    Write-Log "verifying imports"
    & $Python -c "import torch, torchvision; print('torch', torch.__version__)" 2>&1 | Tee-Object -FilePath $Log -Append
    & $Python -c "import open_clip; print('open_clip ok')" 2>&1 | Tee-Object -FilePath $Log -Append
    & $Python -c "import kokoro; print('kokoro ok')" 2>&1 | Tee-Object -FilePath $Log -Append

    Set-Content -Path $Done -Value "ok"
    Write-Log "complete"
} finally {
    Pop-Location
}
