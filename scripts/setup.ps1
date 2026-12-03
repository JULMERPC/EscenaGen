param(
    [switch]$Cuda,
    [switch]$CpuOnly,
    [switch]$SkipDeps
)

$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $PSScriptRoot
$Venv = Join-Path $Root "backend\.venv"
$Python = Join-Path $Venv "Scripts\python.exe"
$LogDir = Join-Path $Root "logs"
New-Item -ItemType Directory -Force -Path $LogDir | Out-Null
$Log = Join-Path $LogDir "setup.log"

function Write-Step($Message) {
    $line = "$(Get-Date -Format o)  $Message"
    Write-Host $Message
    Add-Content -Path $Log -Value $line
}

function Assert-Command($Name, $Hint) {
    if (-not (Get-Command $Name -ErrorAction SilentlyContinue)) {
        throw "$Name not found. $Hint"
    }
}

try {
    Write-Step "== AI Recap Studio setup =="

    Assert-Command "uv" "Install uv: https://docs.astral.sh/uv/"
    Assert-Command "ffmpeg" "Install FFmpeg (winget install Gyan.FFmpeg)"
    Assert-Command "ffprobe" "FFprobe ships with FFmpeg"

    if (-not (Test-Path $Python)) {
        Write-Step "Creating Python 3.12 venv at $Venv"
        & uv venv --python 3.12 $Venv
        if ($LASTEXITCODE -ne 0) { throw "uv venv failed" }
    } else {
        Write-Step "Venv already exists: $Venv"
    }

    if (-not $SkipDeps) {
        $core = Join-Path $Root "backend\requirements-core.txt"
        $ai = Join-Path $Root "backend\requirements-ai.txt"

        Write-Step "Installing core requirements (no torch)"
        & uv pip install --python $Python -r $core
        if ($LASTEXITCODE -ne 0) { throw "core requirements install failed" }

        $torchReady = & $Python -c "import torch; print(torch.__version__)" 2>$null
        if ($LASTEXITCODE -eq 0) {
            Write-Step "PyTorch already installed: $torchReady"
        } elseif ($Cuda) {
            Write-Step "Installing CUDA PyTorch (multi-GB; slow on limited links)"
            & uv pip install --python $Python torch torchvision --index-url https://download.pytorch.org/whl/cu128
            if ($LASTEXITCODE -ne 0) { throw "CUDA PyTorch install failed" }
        } else {
            $wheel = Join-Path $Root "cache\wheels\torch-2.9.1+cpu-cp312-win_amd64.whl"
            if (-not (Test-Path $wheel)) {
                Write-Step "Downloading CPU PyTorch wheel (resumable)"
                & (Join-Path $PSScriptRoot "download-torch.ps1")
                if ($LASTEXITCODE -ne 0) { throw "torch download failed" }
            }
            Write-Step "Installing CPU PyTorch from local wheel"
            & uv pip install --python $Python $wheel
            if ($LASTEXITCODE -ne 0) { throw "torch install failed" }
            Write-Step "Installing torchvision (CPU)"
            & uv pip install --python $Python torchvision --index-url https://download.pytorch.org/whl/cpu
            if ($LASTEXITCODE -ne 0) { throw "torchvision install failed" }
        }

        Write-Step "Installing AI requirements (CLIP, Kokoro)"
        & uv pip install --python $Python -r $ai
        if ($LASTEXITCODE -ne 0) { throw "AI requirements install failed" }
    }

    $envFile = Join-Path $Root ".env"
    if (-not (Test-Path $envFile)) {
        Copy-Item (Join-Path $Root ".env.example") $envFile
        Write-Step "Created .env from .env.example"
    } else {
        Write-Step ".env already exists, left untouched"
    }

    foreach ($dir in @("projects", "cache", "models", "output", "logs")) {
        New-Item -ItemType Directory -Force -Path (Join-Path $Root $dir) | Out-Null
    }

    Write-Step "Verifying imports"
    & $Python -c "import fastapi, uvicorn, pydantic, scenedetect, cv2, torch; print('imports ok'); print('cuda', torch.cuda.is_available())"
    if ($LASTEXITCODE -ne 0) { throw "import verification failed" }

    Write-Step "Setup complete. Run: .\scripts\start.ps1"
}
catch {
    Add-Content -Path $Log -Value "ERROR: $($_.Exception.Message)"
    Write-Error $_.Exception.Message
    exit 1
}
