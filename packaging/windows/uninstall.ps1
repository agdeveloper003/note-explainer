<#
  Note Explainer - uninstaller for Windows.
  Removes the app and its shortcuts. Your projects in Documents\Note Explainer are kept,
  and so are the downloaded models (Ollama and the Hugging Face cache), which other apps may share.
#>
param(
  [string]$InstallDir = (Join-Path $env:LOCALAPPDATA 'Programs\Note Explainer')
)

$ErrorActionPreference = 'Stop'

Write-Host ''
Write-Host '  Disinstallo Note Explainer' -ForegroundColor Red
Write-Host "  Cartella: $InstallDir" -ForegroundColor DarkGray
Write-Host '  I tuoi progetti in Documenti\Note Explainer restano dove sono.' -ForegroundColor DarkGray
$answer = Read-Host '  Confermi? (s/N)'
if ($answer -notmatch '^[sSyY]') { Write-Host '  Annullato.'; exit 0 }

foreach ($folder in @([Environment]::GetFolderPath('Programs'), [Environment]::GetFolderPath('Desktop'))) {
  $link = Join-Path $folder 'Note Explainer.lnk'
  if (Test-Path $link) { Remove-Item $link -Force }
}
if (Test-Path (Join-Path $InstallDir 'pyproject.toml')) {
  Remove-Item $InstallDir -Recurse -Force
}
Write-Host '  Fatto.' -ForegroundColor Green
