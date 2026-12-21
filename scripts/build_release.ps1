<#
  Build the Windows release zip: release\NoteExplainer-<version>-windows.zip

      powershell -ExecutionPolicy Bypass -File scripts\build_release.ps1
#>
$ErrorActionPreference = 'Stop'
$Root = (Resolve-Path (Join-Path $PSScriptRoot '..')).Path
$version = (Select-String -Path (Join-Path $Root 'pyproject.toml') -Pattern '^version = "(.+)"').Matches[0].Groups[1].Value
$name = "NoteExplainer-$version-windows"
$out = Join-Path $Root "release\$name"

Write-Host "Building $name"

Push-Location (Join-Path $Root 'frontend')
try {
  npm ci --no-audit --no-fund
  if ($LASTEXITCODE -ne 0) { throw 'npm ci failed' }
  npm run build
  if ($LASTEXITCODE -ne 0) { throw 'frontend build failed' }
} finally {
  Pop-Location
}

if (Test-Path $out) { Remove-Item $out -Recurse -Force }
New-Item -ItemType Directory -Force $out | Out-Null

$null = robocopy (Join-Path $Root 'src') (Join-Path $out 'src') /E /NFL /NDL /NJH /NJS /NP /XD __pycache__ /XF *.pyc
if ($LASTEXITCODE -ge 8) { throw 'copy src failed' }
foreach ($f in 'pyproject.toml', 'uv.lock', 'README.md', 'LICENSE') { Copy-Item (Join-Path $Root $f) $out }
Copy-Item (Join-Path $Root 'packaging\windows\*') $out
New-Item -ItemType Directory -Force (Join-Path $out 'examples') | Out-Null
Copy-Item (Join-Path $Root 'examples\derivate.pdf') (Join-Path $out 'examples')

$zip = Join-Path $Root "release\$name.zip"
if (Test-Path $zip) { Remove-Item $zip -Force }
Compress-Archive -Path $out -DestinationPath $zip -CompressionLevel Optimal
$size = [math]::Round((Get-Item $zip).Length / 1MB, 1)
Write-Host "Done: $zip ($size MB)"
