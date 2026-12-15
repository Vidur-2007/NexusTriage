# Nexus Triage without Docker (Windows PowerShell). Run from FULL_CODE\:  .\start.ps1
# Starts the API on :8000 in a new window and, if web\ exists, the web app on :5173 here.
$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot
$py = Join-Path $PSScriptRoot "backend\.venv\Scripts\python.exe"
if (-not (Test-Path $py)) { Write-Error "No backend\.venv: follow README 'Setup' first." }
if (-not (Test-Path "data\intake_train.csv")) {
    Write-Warning "data pack not in FULL_CODE\data\ (demo cases, replay and simulation need it)"
}
$api = Start-Process -FilePath $py -ArgumentList "-m", "nexus", "serve", "--host", "127.0.0.1", "--port", "8000" `
    -WorkingDirectory (Join-Path $PSScriptRoot "backend") -PassThru
Write-Host "API: http://127.0.0.1:8000/api  (docs: http://127.0.0.1:8000/docs), process $($api.Id)"
try {
    if (Test-Path "web\package.json") {
        Set-Location web
        if (-not (Test-Path "node_modules")) { npm ci }
        $env:VITE_API_URL = "http://localhost:8000"; $env:VITE_USE_MOCKS = "false"
        npm run dev -- --port 5173
    } else {
        Write-Host "web\ not built yet: API only. Press Ctrl+C to stop."
        Wait-Process -Id $api.Id
    }
} finally {
    Stop-Process -Id $api.Id -ErrorAction SilentlyContinue
}
