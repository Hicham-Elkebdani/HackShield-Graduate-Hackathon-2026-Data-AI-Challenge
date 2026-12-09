param([Parameter(Mandatory = $true)][string]$ProjectRef)
$ErrorActionPreference = 'Stop'
Set-Location (Resolve-Path (Join-Path $PSScriptRoot '..'))
if (-not (Get-Command supabase -ErrorAction SilentlyContinue)) {
  throw 'Supabase CLI introuvable. Installer la CLI officielle avant de lancer ce script.'
}
supabase login
if ($LASTEXITCODE -ne 0) { throw 'Échec de connexion Supabase.' }
supabase link --project-ref $ProjectRef
if ($LASTEXITCODE -ne 0) { throw 'Échec de liaison du projet Supabase.' }
supabase db push --dry-run --remote
if ($LASTEXITCODE -ne 0) { throw 'Prévisualisation de la migration échouée.' }
supabase db push --remote
if ($LASTEXITCODE -ne 0) { throw 'Migration Supabase échouée.' }
Write-Host 'Migration Supabase appliquée.'
