param(
    [string]$Url = "https://download.pytorch.org/whl/cpu/torch-2.9.1%2Bcpu-cp312-cp312-win_amd64.whl",
    [long]$ExpectedBytes = 110856378
)

$ErrorActionPreference = "Continue"
$Root = Split-Path -Parent $PSScriptRoot
$OutDir = Join-Path $Root "cache\wheels"
New-Item -ItemType Directory -Force -Path $OutDir | Out-Null
$Out = Join-Path $OutDir "torch-2.9.1+cpu-cp312-win_amd64.whl"
$Log = Join-Path $Root "logs\torch-download.log"
$Done = Join-Path $Root "logs\torch-download.done"
Remove-Item $Done -ErrorAction SilentlyContinue

for ($attempt = 1; $attempt -le 500; $attempt++) {
    $size = if (Test-Path $Out) { (Get-Item $Out).Length } else { 0 }
    if ($size -ge $ExpectedBytes) { break }
    $stamp = (Get-Date).ToString("HH:mm:ss")
    "$stamp attempt=$attempt have=$size/$ExpectedBytes" | Tee-Object -FilePath $Log -Append
    try {
        curl.exe -sL -C - --connect-timeout 20 --speed-limit 5000 --speed-time 60 `
            --retry 2 --retry-delay 5 -o $Out $Url
    } catch {
        "$stamp curl error: $($_.Exception.Message)" | Tee-Object -FilePath $Log -Append
    }
    Start-Sleep -Seconds 2
}

$final = if (Test-Path $Out) { (Get-Item $Out).Length } else { 0 }
if ($final -ge $ExpectedBytes) {
    "complete bytes=$final" | Tee-Object -FilePath $Log -Append
    Set-Content -Path $Done -Value $final
} else {
    "incomplete bytes=$final expected=$ExpectedBytes" | Tee-Object -FilePath $Log -Append
    exit 1
}
