$ErrorActionPreference = "Stop"
& (Join-Path $PSScriptRoot "start.ps1")
Start-Process "http://127.0.0.1:8100"
