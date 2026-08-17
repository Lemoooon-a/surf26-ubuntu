param(
    [int]$Port = 5173,
    [string]$Bind = "0.0.0.0"
)

$ErrorActionPreference = "Stop"
$projectRoot = Split-Path -Parent $PSScriptRoot
$python = Join-Path $projectRoot "02_yolo_realtime\.venv\Scripts\python.exe"
$dist = Join-Path $PSScriptRoot "dist"

if (-not (Test-Path -LiteralPath $python -PathType Leaf)) {
    throw "Python environment not found: $python"
}
if (-not (Test-Path -LiteralPath (Join-Path $dist "index.html") -PathType Leaf)) {
    throw "Built web files not found. Run npm install and npm run build first."
}

Write-Host "SURF_26 web console: http://127.0.0.1:$Port"
Write-Host "Hotspot access: http://172.20.10.10:$Port"
Write-Host "Press Ctrl+C to stop."
& $python -m http.server $Port --bind $Bind --directory $dist
