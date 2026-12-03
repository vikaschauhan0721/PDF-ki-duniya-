param(
    [string]$HostAddress = "127.0.0.1",
    [int]$Port = 8000,
    [switch]$Rebuild
)

$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $MyInvocation.MyCommand.Path
$PythonExe = Join-Path $Root ".venv\Scripts\python.exe"
$BackendDir = Join-Path $Root "backend"
$FrontendDir = Join-Path $Root "frontend"
$DistIndex = Join-Path $FrontendDir "dist\index.html"

if (-not (Test-Path $PythonExe)) {
    Write-Host "Creating Python virtual environment..."
    python -m venv (Join-Path $Root ".venv")
    & $PythonExe -m pip install -r (Join-Path $BackendDir "requirements.txt")
}

if ($Rebuild -or -not (Test-Path $DistIndex)) {
    Write-Host "Building frontend..."
    Push-Location $FrontendDir
    if (-not (Test-Path (Join-Path $FrontendDir "node_modules"))) {
        npm install
    }
    npm run build
    Pop-Location
}

Write-Host ""
Write-Host "Starting PDF Ki Duniya at http://$($HostAddress):$Port"
Write-Host "Press Ctrl+C to stop."
Write-Host ""

Push-Location $BackendDir
try {
    & $PythonExe -m uvicorn app.main:app --host $HostAddress --port $Port
} finally {
    Pop-Location
}
