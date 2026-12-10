param([switch]$WithVision, [switch]$WithWeb)
$ErrorActionPreference = 'Stop'
Set-Location (Resolve-Path (Join-Path $PSScriptRoot '..'))
if (-not (Test-Path '.venv')) { python -m venv .venv }
$pythonExe = Join-Path (Get-Location) '.venv\Scripts\python.exe'
if (-not (Test-Path $pythonExe)) { throw "Python introuvable dans .venv" }
& $pythonExe -m pip install --upgrade pip
if ($WithVision) { & $pythonExe -m pip install -r requirements-vision.txt }
else { & $pythonExe -m pip install -r requirements.txt }
& $pythonExe scripts/install_ocr.py
if ($LASTEXITCODE -ne 0) { throw "Installation du modèle OCR français incomplète." }
& $pythonExe -m pytest -q
& $pythonExe -m vericlaim.cli evaluate
if ($WithWeb) {
  Push-Location web
  try { npm ci }
  finally { Pop-Location }
}
Write-Host 'Installation et vérifications terminées.'
