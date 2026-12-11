$ErrorActionPreference = 'Stop'
Invoke-RestMethod -Method Post -Uri 'http://localhost:8080/api/simulator/tick?count=1' | ConvertTo-Json -Depth 8
