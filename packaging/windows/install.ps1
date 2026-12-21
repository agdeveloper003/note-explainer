<#
  Note Explainer - installer for Windows.

  Run it from the extracted release folder (double-click "Installa Note Explainer.cmd"),
  or from a git checkout:  powershell -ExecutionPolicy Bypass -File packaging\windows\install.ps1

  What it does:
    1. copies the app to %LOCALAPPDATA%\Programs\Note Explainer (or -InstallDir)
    2. installs uv if missing (it manages Python 3.12 and the CUDA build of PyTorch)
    3. offers to install Ollama if missing
    4. installs the Python dependencies (a few GB, mostly PyTorch)
    5. creates Start menu and Desktop shortcuts
  The AI models are downloaded by the app itself on first launch.
#>
param(
  [string]$InstallDir = (Join-Path $env:LOCALAPPDATA 'Programs\Note Explainer'),
  [switch]$NoShortcuts
)

$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'

function Step($text) { Write-Host "`n  $text" -ForegroundColor White }
function Info($text) { Write-Host "    $text" -ForegroundColor DarkGray }
function Ok($text) { Write-Host "    $text" -ForegroundColor Green }

# Source = release folder (pyproject.toml next to this script) or repository root.
$Source = if (Test-Path (Join-Path $PSScriptRoot 'pyproject.toml')) { $PSScriptRoot } else { (Resolve-Path (Join-Path $PSScriptRoot '..\..')).Path }

Write-Host ''
Write-Host '  Note Explainer' -ForegroundColor Red
Write-Host '  Ascolta i tuoi appunti, tutto in locale.' -ForegroundColor DarkGray

if (-not (Test-Path (Join-Path $Source 'src\note_explainer\static\index.html'))) {
  throw "Interfaccia non compilata in $Source. Da un checkout git esegui prima: cd frontend; npm install; npm run build"
}

# 1. Copy -----------------------------------------------------------------------
Step '1/5  Copio i file'
$same = (Test-Path $InstallDir) -and ((Resolve-Path $InstallDir).Path -eq (Resolve-Path $Source).Path)
if (-not $same) {
  New-Item -ItemType Directory -Force $InstallDir | Out-Null
  $null = robocopy $Source $InstallDir /E /NFL /NDL /NJH /NJS /NP /XD .venv node_modules .git release frontend __pycache__ /XF *.pyc
  if ($LASTEXITCODE -ge 8) { throw "Copia non riuscita (robocopy $LASTEXITCODE)" }
}
Ok $InstallDir

# 2. uv -------------------------------------------------------------------------
Step '2/5  Controllo uv'
$uv = Get-Command uv -ErrorAction SilentlyContinue
if (-not $uv) {
  Info 'Installo uv (gestore di Python, da astral.sh)...'
  Invoke-RestMethod https://astral.sh/uv/install.ps1 | Invoke-Expression
  $env:Path = "$env:USERPROFILE\.local\bin;$env:Path"
  $uv = Get-Command uv -ErrorAction SilentlyContinue
  if (-not $uv) { throw 'Installazione di uv non riuscita. Installalo da https://docs.astral.sh/uv/ e riprova.' }
}
Ok (& uv --version)

# 3. Ollama -----------------------------------------------------------------------
Step '3/5  Controllo Ollama'
$ollama = (Get-Command ollama -ErrorAction SilentlyContinue) -or (Test-Path "$env:LOCALAPPDATA\Programs\Ollama\ollama.exe")
if ($ollama) {
  Ok 'Ollama installato'
} else {
  $answer = Read-Host '    Ollama non e installato: serve per scrivere il copione. Lo installo ora con winget? (S/n)'
  if ($answer -notmatch '^[nN]') {
    winget install --id Ollama.Ollama -e --accept-source-agreements --accept-package-agreements
  } else {
    Info 'Ok, installalo poi da https://ollama.com prima di usare l''app.'
  }
}

# 4. Dependencies -----------------------------------------------------------------
Step '4/5  Installo le dipendenze (qualche GB la prima volta, ci vuole un po'')'
Push-Location $InstallDir
try {
  & uv sync --frozen --no-dev --python 3.12
  if ($LASTEXITCODE -ne 0) { throw 'uv sync non riuscito' }
} finally {
  Pop-Location
}
Ok 'Dipendenze pronte'

# 5. Shortcuts --------------------------------------------------------------------
Step '5/5  Creo i collegamenti'
$exe = Join-Path $InstallDir '.venv\Scripts\note-explainer-gui.exe'
$icon = Join-Path $InstallDir 'src\note_explainer\assets\icon.ico'
if (-not $NoShortcuts) {
  $shell = New-Object -ComObject WScript.Shell
  foreach ($folder in @([Environment]::GetFolderPath('Programs'), [Environment]::GetFolderPath('Desktop'))) {
    $link = $shell.CreateShortcut((Join-Path $folder 'Note Explainer.lnk'))
    $link.TargetPath = $exe
    $link.WorkingDirectory = $InstallDir
    $link.IconLocation = $icon
    $link.Description = 'Ascolta i tuoi appunti'
    $link.Save()
  }
  Ok 'Menu Start e Desktop'
}

Write-Host ''
Write-Host '  Fatto! Apri Note Explainer dal menu Start o dal Desktop.' -ForegroundColor Green
Write-Host '  Al primo avvio l''app scarica i modelli (circa 14 GB in tutto).' -ForegroundColor DarkGray
Write-Host ''
