# YouTube Frame Capture - Launcher (Windows PowerShell)
# Starts backend and frontend in separate windows. Run from project root.

$ErrorActionPreference = "Stop"
$Root = $PSScriptRoot
$BackendDir = Join-Path $Root "backend"
$FrontendDir = Join-Path $Root "frontend"

if (-not (Test-Path (Join-Path $BackendDir ".venv"))) {
    Write-Host "Backend venv not found. Run first: cd backend; python -m venv .venv; .\.venv\Scripts\Activate.ps1; pip install -r requirements.txt" -ForegroundColor Yellow
    exit 1
}
if (-not (Test-Path (Join-Path $FrontendDir "node_modules"))) {
    Write-Host "Frontend node_modules not found. Run first: cd frontend; npm install" -ForegroundColor Yellow
    exit 1
}

Write-Host "Starting Backend (port 8000)..." -ForegroundColor Cyan
Start-Process powershell -ArgumentList @(
    "-NoExit",
    "-Command",
    "Set-Location '$BackendDir'; & '.\.venv\Scripts\Activate.ps1'; uvicorn main:app --reload --port 8000"
)

Start-Sleep -Seconds 2

Write-Host "Starting Frontend (port 5173)..." -ForegroundColor Cyan
Start-Process powershell -ArgumentList @(
    "-NoExit",
    "-Command",
    "Set-Location '$FrontendDir'; npm run dev"
)

Write-Host "Backend: http://127.0.0.1:8000" -ForegroundColor Green
Write-Host "Frontend: http://localhost:5173" -ForegroundColor Green
Write-Host "Close the backend/frontend windows to stop the servers." -ForegroundColor Gray
