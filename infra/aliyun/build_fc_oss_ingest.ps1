param(
  [string]$ProjectRoot = (Resolve-Path (Join-Path $PSScriptRoot "..\..")).Path,
  [string]$OutputZip = (Join-Path $PSScriptRoot "dist\fc-oss-ingest.zip")
)

$ErrorActionPreference = "Stop"

$buildRoot = Join-Path $PSScriptRoot "build\fc-oss-ingest"
$distRoot = Split-Path $OutputZip -Parent

if (Test-Path $buildRoot) {
  Remove-Item -Recurse -Force $buildRoot
}
if (-not (Test-Path $distRoot)) {
  New-Item -ItemType Directory -Path $distRoot | Out-Null
}
if (Test-Path $OutputZip) {
  Remove-Item -Force $OutputZip
}

New-Item -ItemType Directory -Path $buildRoot | Out-Null

Copy-Item -Recurse -Path (Join-Path $ProjectRoot "services\fc-oss-ingest\src\*") -Destination $buildRoot
Copy-Item -Recurse -Path (Join-Path $ProjectRoot "packages\schema\repair_schema") -Destination $buildRoot

Compress-Archive -Path (Join-Path $buildRoot "*") -DestinationPath $OutputZip

Write-Host "Built $OutputZip"

