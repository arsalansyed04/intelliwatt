$ErrorActionPreference = 'SilentlyContinue'
Write-Host 'Stopping IntelliWatt development services...' -ForegroundColor Cyan
$targets = Get-CimInstance Win32_Process | Where-Object {
  ($_.CommandLine -match 'uvicorn app\.main:app.*--port 8000') -or
  ($_.CommandLine -match 'spring-boot:run') -or
  ($_.CommandLine -match 'vite.*127\.0\.0\.1.*5173') -or
  ($_.CommandLine -match 'npm run dev')
}
foreach ($p in $targets) {
  Write-Host "Stopping PID $($p.ProcessId): $($p.Name)"
  Stop-Process -Id $p.ProcessId -Force -ErrorAction SilentlyContinue
}
Write-Host 'Stop request sent. If a service window remains, inspect its terminal before closing it.'
