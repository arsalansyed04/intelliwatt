$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
$backend = Join-Path $root 'backend'
$frontend = Join-Path $root 'frontend'
$ml = Join-Path $root 'ml-service'
function Test-Port($port) { $c = Get-NetTCPConnection -State Listen -LocalPort $port -ErrorAction SilentlyContinue; return [bool]$c }
if (-not (Get-Command java -ErrorAction SilentlyContinue)) { throw 'Java is missing. Run SETUP_INTELLIWATT.bat after installing Java 21+.' }
if (-not (Get-Command node -ErrorAction SilentlyContinue)) { throw 'Node.js is missing. Install Node.js 20+ first.' }
if (-not (Test-Path (Join-Path $frontend 'node_modules'))) { throw 'Frontend dependencies are missing. Run SETUP_INTELLIWATT.bat first.' }
if (-not (Test-Path (Join-Path $ml 'requirements.txt'))) { throw 'ML service files are missing from this package.' }
Write-Host 'Starting IntelliWatt services...' -ForegroundColor Cyan
if (-not (Test-Port 8080)) {
  Start-Process powershell -WorkingDirectory $backend -ArgumentList '-NoExit','-ExecutionPolicy','Bypass','-Command',"Set-Location '$backend'; .\mvnw.cmd spring-boot:run"
} else { Write-Host 'Backend port 8080 is already in use; leaving existing service alone.' }
if (-not (Test-Port 8000)) {
  Start-Process powershell -WorkingDirectory $ml -ArgumentList '-NoExit','-ExecutionPolicy','Bypass','-Command',"Set-Location '$ml'; python -m uvicorn app.main:app --host 127.0.0.1 --port 8000"
} else { Write-Host 'ML port 8000 is already in use; leaving existing service alone.' }
if (-not (Test-Port 5173)) {
  Start-Process powershell -WorkingDirectory $frontend -ArgumentList '-NoExit','-ExecutionPolicy','Bypass','-Command',"Set-Location '$frontend'; npm run dev"
} else { Write-Host 'Frontend port 5173 is already in use; leaving existing service alone.' }
Write-Host 'Waiting for services to initialize...'
Start-Sleep -Seconds 8
Start-Process 'http://127.0.0.1:5173'
Write-Host 'Requested dashboard at http://127.0.0.1:5173' -ForegroundColor Green
Write-Host 'Service windows remain open so you can see errors. Close only after stopping the services.'
