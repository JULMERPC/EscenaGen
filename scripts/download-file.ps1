param(
    [Parameter(Mandatory = $true)][string]$Url,
    [Parameter(Mandatory = $true)][string]$Out,
    [long]$ExpectedBytes = 0
)

$ErrorActionPreference = "Continue"
$Root = Split-Path -Parent $PSScriptRoot
if (-not [System.IO.Path]::IsPathRooted($Out)) { $Out = Join-Path $Root $Out }
$dir = Split-Path -Parent $Out
New-Item -ItemType Directory -Force -Path $dir | Out-Null
$Log = Join-Path $Root ("logs\download-" + ([System.IO.Path]::GetFileName($Out)) + ".log")

for ($attempt = 1; $attempt -le 1000; $attempt++) {
    $size = if (Test-Path $Out) { (Get-Item $Out).Length } else { 0 }
    if ($ExpectedBytes -gt 0 -and $size -ge $ExpectedBytes) { break }
    $stamp = (Get-Date).ToString("HH:mm:ss")
    "$stamp attempt=$attempt have=$size/$ExpectedBytes" | Add-Content -Path $Log
    try {
        curl.exe -sL -C - --connect-timeout 20 --speed-limit 5000 --speed-time 60 `
            --retry 2 --retry-delay 5 -o $Out $Url
    } catch {
        "$stamp curl error: $($_.Exception.Message)" | Add-Content -Path $Log
    }
    Start-Sleep -Seconds 2
}

$final = if (Test-Path $Out) { (Get-Item $Out).Length } else { 0 }
if ($ExpectedBytes -gt 0 -and $final -lt $ExpectedBytes) {
    "incomplete bytes=$final expected=$ExpectedBytes" | Add-Content -Path $Log
    exit 1
}
"complete bytes=$final" | Add-Content -Path $Log
