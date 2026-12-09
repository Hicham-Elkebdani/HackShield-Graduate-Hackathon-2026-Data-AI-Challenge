$ErrorActionPreference = 'Stop'
Set-Location (Resolve-Path (Join-Path $PSScriptRoot '..'))
& '.venv\Scripts\python.exe' -m uvicorn vericlaim.api:app --host 127.0.0.1 --port 8000
