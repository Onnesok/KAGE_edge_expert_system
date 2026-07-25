# KAGE — Web-first launcher (Windows)
# Double-click or: powershell -ExecutionPolicy Bypass -File scripts/start_kage.ps1
#
# Starts Python kage-api (REST + WebSocket + tools) and Next.js web UI.
# Caregivers only need http://localhost:3000/app after this runs.

$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $PSScriptRoot

Write-Host ""
Write-Host "========================================" -ForegroundColor Cyan
Write-Host "  KAGE — starting web-first stack" -ForegroundColor Cyan
Write-Host "========================================" -ForegroundColor Cyan
Write-Host ""

# --- Python API (port 8000 + WS 8765) ---
$apiDir = Join-Path $Root "kage-api"
$apiCmd = @"
Set-Location '$Root'
`$env:KAGE_API_PORT = '8000'
`$env:KAGE_WS_PORT = '8765'
python '$apiDir\main.py'
"@

Start-Process powershell -ArgumentList @(
  "-NoExit",
  "-Command",
  $apiCmd
) -WindowStyle Minimized

Write-Host "[1/2] KAGE API starting (minimized window)..." -ForegroundColor Green
Write-Host "      REST  http://localhost:8000" -ForegroundColor DarkGray
Write-Host "      WS    ws://localhost:8765" -ForegroundColor DarkGray

Start-Sleep -Seconds 3

# --- Next.js web UI (port 3000) ---
$webDir = Join-Path $Root "kage-web"

if (-not (Test-Path (Join-Path $webDir "node_modules"))) {
  Write-Host "[2/2] Installing npm dependencies..." -ForegroundColor Yellow
  Push-Location $webDir
  npm install
  Pop-Location
}

if (-not (Test-Path (Join-Path $webDir ".next"))) {
  Write-Host "[2/2] Building Next.js (first run)..." -ForegroundColor Yellow
  Push-Location $webDir
  npm run build
  Pop-Location
}

$webCmd = @"
Set-Location '$webDir'
npm run dev
"@

Start-Process powershell -ArgumentList @(
  "-NoExit",
  "-Command",
  $webCmd
) -WindowStyle Minimized

Write-Host "[2/2] Next.js starting (minimized window)..." -ForegroundColor Green
Write-Host "      Web   http://localhost:3000" -ForegroundColor DarkGray
Write-Host "      App   http://localhost:3000/app" -ForegroundColor DarkGray

Start-Sleep -Seconds 4

Write-Host ""
Write-Host "Opening caregiver console in browser..." -ForegroundColor Cyan
Start-Process "http://localhost:3000/app"

Write-Host ""
Write-Host "Done. Use the browser only — no terminal needed for daily use." -ForegroundColor Green
Write-Host "System tab in the left panel shows API / ELSA / Ollama status." -ForegroundColor DarkGray
Write-Host ""
