# IntelliWatt

**AI-based smart energy monitoring and appliance analysis system.** A smart-plug prototype that measures what one
appliance draws, protects it with a relay, sends readings to a backend, stores them and runs analytics on top.

B.Tech (Electronics and Computer Engineering) project, VIT Chennai, 2026, by Syed Arsalan, Aditya Mishra and Aditya
Dwivedi. Guide: Dr. Senthil Kumar A M.

<p align="center">
  <img src="docs/images/rig-prototype.jpg" alt="IntelliWatt hardware prototype: dual socket, PZEM-004T, relay, ESP32, OLED and push button on a board" width="640">
</p>

```mermaid
flowchart LR
  PZEM[PZEM-004T v3<br/>V, I, P, E, f, PF] -->|UART2 Modbus-RTU 9600| ESP[ESP32<br/>local relay protection<br/>OLED, LEDs, ring buffer]
  ESP -->|HTTP POST /api/device-readings<br/>X-Device-Key| API[Spring Boot API :8080]
  SIM[Simulator] -->|SIMULATOR source| API
  API --> DB[(H2 demo / MySQL target)]
  API -->|/health, /models| ML[FastAPI ML :8000<br/>Ridge models]
  UI[React + TypeScript dashboard :5173] -->|REST polling, 2 s| API
```

## What is in this repository

| Folder | Contents |
|---|---|
| [`firmware/`](firmware/) | ESP32 sketch: PZEM-004T v3 polling, latched relay protection (5 A / 1000 W / 180–260 V), OLED + LEDs, local web page, authenticated HTTP telemetry through a 150-record ring buffer |
| [`backend/`](backend/) | Spring Boot 3.3 (Java 21) REST API, H2 demo profile, MySQL profile + Flyway migration |
| [`frontend/`](frontend/) | React 19 + TypeScript dashboard: Overview, Appliances, Energy analytics, AI insights, Precautions, Wallet, System |
| [`ml-service/`](ml-service/) | FastAPI service, iAWE data pipeline, Ridge forecasting, MAD anomaly scoring, IntelliPoints arithmetic, saved models |
| [`docs/`](docs/) | Architecture, API contract, hardware pin map and safety, ML notes, generated results, verification status |
| [`scripts/`](scripts/) | Windows setup / start / stop / test scripts |

## Implementation status

The project report separates what is built from what has been shown to work, and so does this README.

| Area | Status |
|---|---|
| ESP32 + PZEM-004T v3 hardware integration | Verified on the team's prototype |
| Local relay protection in firmware | Implemented; dated bench-test evidence still to be recorded |
| Device → backend telemetry (`POST /api/device-readings`) | Implemented in firmware and backend; end-to-end run on the rig not yet documented |
| Backend REST API, H2 persistence, simulator, analytics | Implemented (subset of the full spec), covered by API tests |
| MySQL profile | Configured; not fully verified |
| React dashboard with provenance badges and offline states | Implemented |
| ML service: saved Ridge models, `/health`, `/models`, `/predict` | Implemented |
| Live anomaly detection (rolling-window MAD on power, current, voltage) | Implemented in the backend and shown on AI insights; tested with simulated and posted readings, not yet on the rig |
| Forecast / health scores in the dashboard | **Not integrated end to end** |
| Remote relay commands | Queue only; delivery and acknowledgement missing |
| IntelliPoints rewards | Formula only (`ml-service/intelliwatt_ml/rewards.py`); no points are awarded |
| Authentication, device provisioning, TLS | Not implemented: keep the backend on a trusted local network |

## Results in brief

On the saved next-minute tests the Ridge models for the fridge, laptop and iron **do not beat** the persistence
baseline (−655 %, −24 %, −48 %). A fridge next-hour artifact looks better (+59 %), but its target and baseline
alignment are unvalidated. Full table: [docs/RESULTS.md](docs/RESULTS.md) (generated from the JSON artifacts).

## Quick start (Windows)

Prerequisites: Java 21+, Node.js 20+, Python 3.12+.

1. Run `SETUP_INTELLIWATT.bat` once (installs frontend and ML dependencies).
2. Run `START_INTELLIWATT.bat`. It opens the backend, ML service and dashboard in separate windows.
3. Open http://127.0.0.1:5173 and click **Add simulator reading**. Readings are labelled `SIMULATOR`.
4. Health checks: http://localhost:8080/api/health and http://localhost:8000/health.
5. `STOP_INTELLIWATT.bat` stops everything; `scripts/test-all.ps1` runs every test suite.

### Manual start (any OS)

```bash
# backend (needs Maven, or use mvnw.cmd on Windows)
cd backend && mvn spring-boot:run

# ML service
cd ml-service && pip install -r requirements.txt && python -m uvicorn app.main:app --port 8000

# dashboard
cd frontend && npm ci && npm run dev
```

Configuration is read from environment variables; see [`.env.example`](.env.example). Never commit real keys.

## Firmware

Copy `firmware/esp32_pzem_monitor/config.example.h` to `config.h` (git-ignored), fill in Wi-Fi, the laptop's LAN
address and the device key, then follow [`README_FLASHING.md`](firmware/esp32_pzem_monitor/README_FLASHING.md).
Libraries: `PZEM004Tv30`, `Adafruit_SSD1306`, `Adafruit_GFX`, `WebSockets`. The Review III local-dashboard sketch is kept,
with credentials removed, in `firmware/legacy/`.

| Function | GPIO |
|---|---|
| PZEM UART2 RX / TX | 16 / 17 |
| OLED SDA / SCL (0x3C) | 21 / 22 |
| Relay IN | 26 |
| LEDs green / blue / red | 32 / 33 / 25 |
| Button | 27 |

## Hardware

### Circuit diagram

![Block-level circuit diagram: AC mains through the PZEM-004T v3 and relay module to the appliance, with the ESP32 on UART2 and a 220 V to 5 V supply](docs/images/circuit-diagram.png)

> The diagram shows the relay on **GPIO4**, while the firmware drives **GPIO26**. Check which one your board is wired
> to and change `RELAY_PIN` if needed (see [docs/HARDWARE.md](docs/HARDWARE.md)). Fuse/MCB and enclosure are omitted
> from the diagram for clarity.

### Wiring illustration

![Wiring illustration: protection, CT on the live wire, PZEM-004T, relay, dual socket, AC-DC supply, ESP32 with OLED and push button](docs/images/wiring-illustration.png)

### The prototype

<p>
  <img src="docs/images/rig-photo-1.jpg" alt="Prototype rig, angled view" width="380">
  <img src="docs/images/rig-photo-2.jpg" alt="Prototype rig, second angled view" width="380">
</p>

### Dashboards

React dashboard (this repository's `frontend/`). The badges show these readings came from the simulator:

![IntelliWatt React dashboard overview](docs/images/dashboard.jpg)

Review III local page served by the ESP32 itself (`firmware/legacy/`), showing live PZEM readings and relay control:

![ESP32 local dashboard with voltage, current, power, energy, frequency, power factor and relay buttons](docs/images/esp32-local-dashboard.jpg)

> **Mains safety.** This rig switches 230 V. Build it only inside an enclosure with an upstream fuse/MCB, never work
> on live wiring, and do not treat the firmware trip as certified protection. See [docs/HARDWARE.md](docs/HARDWARE.md).

## API

| Method | Path | Notes |
|---|---|---|
| GET | `/api/health`, `/api/system/status` | Backend, database and ML status |
| GET | `/api/appliances`, `/api/appliances/{id}/live`, `/readings`, `/analytics` | Inventory, latest reading, history, energy / cost / peak |
| GET | `/api/appliances/{id}/ai` | ML service status, anomaly events; no fabricated forecasts |
| GET | `/api/appliances/{id}/anomalies?hours=24` | Anomaly episodes and the detector's current baseline ([docs/ANOMALY_DETECTION.md](docs/ANOMALY_DETECTION.md)) |
| GET / POST | `/api/appliances/{id}/recommendations`, `/api/recommendations/{id}/dismiss`, `/commit` | Rule-backed advisories |
| GET | `/api/wallet`, `/api/store/items` | Ledger view; no points awarded |
| POST | `/api/devices/{id}/commands` | Queued only |
| POST | `/api/device-readings` | Device ingestion with `X-Device-Key`, deduplicated on (device, boot, seq); response includes the reading's anomaly score |
| POST | `/api/simulator/tick` | Synthetic `SIMULATOR` readings |

Details: [docs/API_CONTRACT.md](docs/API_CONTRACT.md). Swagger UI runs at http://localhost:8080/swagger-ui.html.

## Data

Models were trained on the iAWE dataset (Batra et al., BuildSys 2013). The raw data is not redistributed here;
see [docs/ML.md](docs/ML.md) to download and retrain.

## Licence

MIT, see [LICENSE](LICENSE).
