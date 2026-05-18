param(
  [string]$Python = "C:\Users\55036\.cache\codex-runtimes\codex-primary-runtime\dependencies\python\python.exe",
  [string]$HostName = "127.0.0.1",
  [int]$Port = 8080
)

$ErrorActionPreference = "Stop"
$ProjectRoot = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
$ChunksPath = Join-Path $ProjectRoot "data\cloud-search\combined_chunks.jsonl"
$WebPath = Join-Path $ProjectRoot "apps\web-repair\index.html"

Set-Location $ProjectRoot

Write-Host "Syncing cloud chunks from OSS..."
& $Python infra\aliyun\cloud_search_sync.py

if (-not (Test-Path $ChunksPath)) {
  throw "Cloud chunks file not found: $ChunksPath"
}

Write-Host ""
Write-Host "Starting API with cloud chunks:"
Write-Host $ChunksPath
Write-Host ""
Write-Host "Open the web app:"
Write-Host $WebPath
Write-Host ""
Write-Host "API URL: http://$HostName`:$Port"
Write-Host "Press Ctrl+C to stop."

& $Python services\api-query\src\api_query\server.py --host $HostName --port $Port --chunks $ChunksPath

