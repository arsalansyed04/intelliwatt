# Architecture
```mermaid
flowchart LR
 ESP[ESP32 + PZEM-004T] -->|POST /api/device-readings + X-Device-Key| API[Spring Boot :8080]
 SIM[Dashboard simulator button] -->|POST /api/simulator/tick| API
 API --> DB[(H2 demo / MySQL target)]
 API -->|health + models HTTP| ML[FastAPI :8000]
 UI[React dashboard :5173] -->|REST polling every 2s| API
 API --> UI
```
Device protection remains local to firmware and independent from dashboard/ML availability. The browser does not use WebSockets or SSE.
