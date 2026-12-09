$ErrorActionPreference = 'Stop'
Set-Location (Resolve-Path (Join-Path $PSScriptRoot '..'))
$options = @('vericlaim.api:app', '--host', '127.0.0.1', '--port', '8000')
if (Test-Path -LiteralPath '.env' -PathType Leaf) {
    $options += @('--env-file', '.env')
}
& '.venv\Scripts\python.exe' -m uvicorn @options
