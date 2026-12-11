$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
Write-Host "`n=== IntelliWatt first-time setup ===" -ForegroundColor Cyan
foreach ($cmd in @('java','node','npm','python')) {
  if (-not (Get-Command $cmd -ErrorAction SilentlyContinue)) { Write-Host "Missing prerequisite: $cmd" -ForegroundColor Red; $missing = $true }
}
if ($missing) { Write-Host 'Install Java 21+, Node.js 20+, and Python 3.12+, then rerun this script.'; exit 1 }
java -version
node --version
python --version
Write-Host "`nInstalling frontend dependencies..."
Push-Location (Join-Path $root 'frontend')
npm install
if ($LASTEXITCODE -ne 0) { Pop-Location; throw 'npm install failed' }
Pop-Location
Write-Host "`nInstalling ML service dependencies..."
python -m pip install -r (Join-Path $root 'ml-service\requirements.txt') pytest httpx
if ($LASTEXITCODE -ne 0) { throw 'ML dependency installation failed' }
Write-Host "`nSetup complete. Run START_INTELLIWATT.bat from the project root." -ForegroundColor Green
