# Process IDs are reused by Windows; ancestry alone is not proof of ownership.
function Get-RecapServiceProcesses {
    param([object[]]$Processes, [string]$ProjectRoot, [int]$VerifiedBackendId = 0)
    $backendPython = Join-Path $ProjectRoot 'backend\.venv\Scripts\python.exe'
    $voiceDemo = Join-Path $ProjectRoot '.venv-qwen-tts\Scripts\qwen-tts-demo.exe'
    $voiceModel = Join-Path $ProjectRoot 'models\qwen3-tts-0.6b-base'
    $ollamaExe = Join-Path $ProjectRoot 'tools\ollama\ollama.exe'
    $byId = @{}
    $selected = @{}
    foreach ($process in $Processes) { $byId[[int]$process.ProcessId] = $process }
    foreach ($process in $Processes) {
        if (-not $process.CreationDate) { continue }
        $command = [string]$process.CommandLine
        $python = $process.Name -match '^python(w)?\.exe$'
        $backend = $python -and $command -match 'backend\.main:app' -and (
            $process.ExecutablePath -eq $backendPython -or
            ($VerifiedBackendId -gt 0 -and $process.ProcessId -eq $VerifiedBackendId))
        $voice = ($python -or $process.ExecutablePath -eq $voiceDemo) -and
            $command.IndexOf($voiceDemo, [StringComparison]::OrdinalIgnoreCase) -ge 0 -and
            $command.IndexOf($voiceModel, [StringComparison]::OrdinalIgnoreCase) -ge 0
        $ollama = $process.ExecutablePath -eq $ollamaExe -and $command -match '\bserve\b'
        if ($backend -or $voice -or $ollama) { $selected[[int]$process.ProcessId] = $process }
    }
    do {
        $added = $false
        foreach ($process in $Processes) {
            if ($selected.ContainsKey([int]$process.ProcessId)) { continue }
            $parentId = [int]$process.ParentProcessId
            if (-not $selected.ContainsKey($parentId)) { continue }
            $parent = $byId[$parentId]
            if (-not $process.CreationDate -or $process.CreationDate -lt $parent.CreationDate) { continue }
            $command = [string]$process.CommandLine
            $pythonWorker = $process.Name -match '^python(w)?\.exe$' -and
                $command -match 'backend\.main:app|qwen-tts-demo|multiprocessing\.spawn|spawn_main'
            $mediaWorker = $process.Name -match '^ff(mpeg|probe)\.exe$'
            $ollamaWorker = $process.ExecutablePath -and
                ([string]$process.ExecutablePath).StartsWith((Join-Path $ProjectRoot 'tools\ollama\'), [StringComparison]::OrdinalIgnoreCase)
            if ($pythonWorker -or $mediaWorker -or $ollamaWorker) {
                $selected[[int]$process.ProcessId] = $process
                $added = $true
            }
        }
    } while ($added)
    $selected.Values
}

function Test-RecapProcessIdentity {
    param($Expected, $Actual)
    if (-not $Expected -or -not $Actual -or -not $Expected.CreationDate -or -not $Actual.CreationDate) { return $false }
    return ($Expected.ProcessId -eq $Actual.ProcessId -and
        $Expected.CreationDate -eq $Actual.CreationDate -and
        $Expected.Name -eq $Actual.Name -and
        $Expected.ExecutablePath -eq $Actual.ExecutablePath -and
        $Expected.CommandLine -eq $Actual.CommandLine)
}
