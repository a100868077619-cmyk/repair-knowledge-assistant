param(
  [string]$Distro = "Ubuntu",
  [string]$HostName = "127.0.0.1",
  [int]$Port = 8080
)

$ErrorActionPreference = "Stop"
$ProjectRoot = "/home/hj/projects/repair-knowledge-assistant"
$WebPath = "$ProjectRoot/apps/web-repair/index.html"

Write-Host ""
Write-Host "Starting cloud-backed web loop in WSL:"
Write-Host $ProjectRoot
Write-Host ""
Write-Host "Open the web app from WSL path:"
Write-Host $WebPath
Write-Host ""
Write-Host "API URL: http://$HostName`:$Port"
Write-Host "Press Ctrl+C to stop."

wsl -d $Distro -- bash -lc "cd $ProjectRoot && HOST_NAME=$HostName PORT=$Port ./scripts/start_cloud_web.sh"