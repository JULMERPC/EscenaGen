$ErrorActionPreference = 'Stop'
. (Join-Path $PSScriptRoot 'service-processes.ps1')
$root = [IO.Path]::GetFullPath((Split-Path -Parent $PSScriptRoot))
$now = [datetime]'2026-12-03T02:12:00'
function Process-Record($id, $parent, $name, $exe, $command, $created) {
    [pscustomobject]@{ProcessId=$id; ParentProcessId=$parent; Name=$name; ExecutablePath=$exe; CommandLine=$command; CreationDate=$created}
}
$demo = Join-Path $root '.venv-qwen-tts\Scripts\qwen-tts-demo.exe'
$model = Join-Path $root 'models\qwen3-tts-0.6b-base'
$voice = Process-Record 15752 19880 'python.exe' 'C:\Python\python.exe' "python `"$demo`" `"$model`"" $now
$backendExe = Join-Path $root 'backend\.venv\Scripts\python.exe'
$backend = Process-Record 20424 1 'python.exe' $backendExe 'python -m uvicorn backend.main:app' $now
$records = @(
    $voice,
    (Process-Record 12408 15752 'python.exe' 'C:\Python\python.exe' "python `"$demo`" `"$model`"" $now.AddSeconds(1)),
    (Process-Record 19792 15752 'Taskmgr.exe' $null $null $now.AddHours(-8)),
    (Process-Record 19793 15752 'Taskmgr.exe' 'C:\Windows\Taskmgr.exe' 'Taskmgr.exe' $now.AddSeconds(1)),
    (Process-Record 19794 15752 'ffmpeg.exe' 'C:\ffmpeg.exe' 'ffmpeg old.mp4' $now.AddHours(-1)),
    $backend,
    (Process-Record 13764 20424 'python.exe' 'C:\Python\python.exe' 'python -m uvicorn backend.main:app' $now.AddSeconds(1)),
    (Process-Record 30001 13764 'ffmpeg.exe' 'C:\ffmpeg.exe' 'ffmpeg input.mp4' $now.AddSeconds(2)),
    (Process-Record 40001 1 'python.exe' 'C:\Python\python.exe' 'python another-project.py' $now),
    (Process-Record 40002 1 'python.exe' $backendExe 'python unrelated.py' $now),
    (Process-Record 50001 1 'ollama.exe' (Join-Path $root 'tools\ollama\ollama.exe') 'ollama.exe serve' $now),
    (Process-Record 50002 50001 'ollama.exe' (Join-Path $root 'tools\ollama\ollama.exe') 'ollama.exe runner' $now.AddSeconds(1))
)
$selected = @(Get-RecapServiceProcesses $records $root)
$expected = @(12408,13764,15752,20424,30001,50001,50002)
$actual = @($selected.ProcessId | Sort-Object)
if (($actual -join ',') -ne ($expected -join ',')) { throw "Seleccion incorrecta: $($actual -join ',')" }
if (-not (Test-RecapProcessIdentity $voice $voice)) { throw 'No reconoce un proceso identico' }
$reused = Process-Record 15752 1 'Taskmgr.exe' 'C:\Windows\Taskmgr.exe' 'Taskmgr.exe' $now.AddSeconds(10)
if (Test-RecapProcessIdentity $voice $reused) { throw 'Acepto un PID reutilizado' }
$restarted = Process-Record 15752 19880 $voice.Name $voice.ExecutablePath $voice.CommandLine $now.AddSeconds(10)
if (Test-RecapProcessIdentity $voice $restarted) { throw 'Acepto una instancia distinta del mismo ejecutable' }
Write-Host 'OK: Task Manager excluido; PID antiguo y otros Python excluidos; servicios e hijos validos incluidos; identidad verificada.'
