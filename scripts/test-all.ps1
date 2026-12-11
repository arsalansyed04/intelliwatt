$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
Push-Location "$root\backend"
.\mvnw.cmd test
if ($LASTEXITCODE -ne 0) { throw "Backend tests failed: $LASTEXITCODE" }
Pop-Location
Push-Location "$root\frontend"
npm test
if ($LASTEXITCODE -ne 0) { throw "Frontend tests failed: $LASTEXITCODE" }
npm run lint
if ($LASTEXITCODE -ne 0) { throw "Frontend lint failed: $LASTEXITCODE" }
npm run build
if ($LASTEXITCODE -ne 0) { throw "Frontend build failed: $LASTEXITCODE" }
Pop-Location
Push-Location "$root\ml-service"
python -m pytest -q
if ($LASTEXITCODE -ne 0) { throw "ML service tests failed: $LASTEXITCODE" }
Pop-Location
Write-Host 'All backend, frontend and ML tests passed.' -ForegroundColor Green
