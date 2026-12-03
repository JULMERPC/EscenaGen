$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $PSScriptRoot
try {
    $config = Invoke-RestMethod 'http://127.0.0.1:7861/config' -TimeoutSec 2
    $isQwen = if ($config -is [string]) {
        $config -match '"api_name"\s*:\s*"run_voice_clone"'
    } else {
        @($config.dependencies | ForEach-Object { $_.api_name }) -contains 'run_voice_clone'
    }
    if ($isQwen) {
        Write-Host 'Qwen de voz ya está listo en localhost:7861'
        return
    }
    throw 'El puerto 7861 pertenece a otro servicio.'
} catch {
    if ($_.Exception.Message -eq 'El puerto 7861 pertenece a otro servicio.') { throw }
}
$Exe = Join-Path $Root '.venv-qwen-tts\Scripts\qwen-tts-demo.exe'
$Model = Join-Path $Root 'models\qwen3-tts-0.6b-base'
$PidFile = Join-Path $Root 'logs\qwen-tts.pid'
if (Get-NetTCPConnection -LocalPort 7861 -State Listen -ErrorAction SilentlyContinue) {
    throw 'El puerto de voz está ocupado; no se iniciará otra copia de Qwen.'
}
if (Test-Path $PidFile) {
    $savedVoicePid = Get-Content -LiteralPath $PidFile -ErrorAction SilentlyContinue
    $pendingVoice = if ($savedVoicePid) { Get-Process -Id ([int]$savedVoicePid) -ErrorAction SilentlyContinue }
    if ($pendingVoice -and $pendingVoice.Path -eq $Exe) {
        Write-Host 'Qwen de voz ya se está cargando en segundo plano.'
        return
    }
}
if (-not (Test-Path $Exe) -or -not (Test-Path (Join-Path $Model 'model.safetensors'))) {
    throw 'Instala Qwen3-TTS y sus pesos antes de iniciar la voz personal.'
}
$env:HF_HOME = Join-Path $Root '.cache\qwen-tts'
$env:HF_HUB_DISABLE_XET = '1'
$env:PYTHONIOENCODING = 'utf-8'
$env:GRADIO_TEMP_DIR = Join-Path $Root 'cache\qwen-gradio'
New-Item -ItemType Directory -Force -Path (Join-Path $Root 'logs') | Out-Null
$arguments = '"' + $Model + '" --device cpu --dtype float32 --no-flash-attn --ip 127.0.0.1 --port 7861 --concurrency 1'
$proc = Start-Process -FilePath $Exe -ArgumentList $arguments -WorkingDirectory $Root -WindowStyle Hidden -PassThru `
    -RedirectStandardOutput (Join-Path $Root 'logs\qwen-tts.out.log') `
    -RedirectStandardError (Join-Path $Root 'logs\qwen-tts.err.log')
Set-Content -LiteralPath (Join-Path $Root 'logs\qwen-tts.pid') -Value $proc.Id
Write-Host 'Iniciando Qwen de voz en segundo plano; puede tardar en cargar.'
