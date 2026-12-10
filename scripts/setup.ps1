param([switch]$WithVision, [switch]$WithWeb)
$ErrorActionPreference = 'Stop'
Set-Location (Resolve-Path (Join-Path $PSScriptRoot '..'))
$pythonExe = if (Test-Path '.venv\Scripts\python.exe') { '.\.venv\Scripts\python.exe' } else { 'python' }
$options = @('scripts/setup_local.py')
if ($WithVision) { $options += '--vision' }
& $pythonExe @options
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
if ($WithWeb) {
  Push-Location web
  try { npm.cmd ci; if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE } }
  finally { Pop-Location }
}
Write-Host 'Installation et vérifications terminées.'
