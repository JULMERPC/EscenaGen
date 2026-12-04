param([int]$Port = 8100)

$ErrorActionPreference = 'Stop'
$Root = [IO.Path]::GetFullPath((Split-Path -Parent $PSScriptRoot)).TrimEnd('\')
. (Join-Path $PSScriptRoot 'service-processes.ps1')
$Processes = @(Get-CimInstance Win32_Process)
$backendId = 0
try {
    $health = Invoke-RestMethod "http://127.0.0.1:$Port/api/health" -TimeoutSec 2
    if ($health.status -eq 'ok' -and [IO.Path]::GetFullPath($health.data_dir).TrimEnd('\') -eq $Root) {
        $listener = Get-NetTCPConnection -LocalPort $Port -State Listen -ErrorAction SilentlyContinue | Select-Object -First 1
        if ($listener) { $backendId = [int]$listener.OwningProcess }
    }
} catch { }
$Owned = @(Get-RecapServiceProcesses -Processes $Processes -ProjectRoot $Root -VerifiedBackendId $backendId)
$Failures = [Collections.Generic.List[string]]::new()
$Visited = [Collections.Generic.HashSet[int]]::new()

function Stop-RecapService([object]$Expected) {
    $serviceId = [int]$Expected.ProcessId
    if (-not $Visited.Add($serviceId)) { return }
    foreach ($child in $Owned | Where-Object ParentProcessId -EQ $serviceId) {
        if ($child.CreationDate -ge $Expected.CreationDate) { Stop-RecapService $child }
    }
    # Verify the current executable and creation time, not just its PID.
    $actual = Get-CimInstance Win32_Process -Filter "ProcessId=$serviceId" | Select-Object -First 1
    if (-not $actual) { return }
    if (-not (Test-RecapProcessIdentity $Expected $actual)) {
        Write-Warning "Se omitio el PID $serviceId porque cambio de identidad."
        return
    }
    try {
        Stop-Process -Id $serviceId -Force -ErrorAction Stop
        Write-Host "Detenido: $($Expected.Name) (PID $serviceId)"
    } catch {
        if (Get-CimInstance Win32_Process -Filter "ProcessId=$serviceId") {
            $Failures.Add("$($Expected.Name) (PID $serviceId): $($_.Exception.Message)")
        }
    }
}
foreach ($process in $Owned) { Stop-RecapService $process }

foreach ($name in @('backend.pid', 'qwen-tts.pid', 'ollama.pid')) {
    $pidPath = Join-Path $Root "logs\$name"
    if (Test-Path -LiteralPath $pidPath) {
        $value = Get-Content -LiteralPath $pidPath -ErrorAction SilentlyContinue
        $recordedId = 0
        if ([int]::TryParse([string]$value, [ref]$recordedId) -and
            -not (Get-Process -Id $recordedId -ErrorAction SilentlyContinue)) {
            Remove-Item -LiteralPath $pidPath
        }
    }
}
$remaining = @()
foreach ($servicePort in @($Port, 7861, 11434)) {
    if (@(Get-NetTCPConnection -LocalPort $servicePort -State Listen -ErrorAction SilentlyContinue).Count) { $remaining += $servicePort }
}
foreach ($failure in $Failures) { Write-Warning $failure }
if ($remaining.Count -or $Failures.Count) {
    if ($remaining.Count) { Write-Warning "Puertos todavia ocupados: $($remaining -join ', '). No se cierran programas ajenos al proyecto." }
    exit 1
}
Write-Host 'AI Recap Studio, Qwen de voz y Ollama apagados.' -ForegroundColor Green
Write-Host 'Tus proyectos, modelos y videos permanecen guardados.'
