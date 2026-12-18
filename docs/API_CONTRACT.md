# API contract — implemented subset
Base URL: `http://localhost:8080`.

| Method | Path | Purpose |
|---|---|---|
| GET | `/` | Service metadata |
| GET | `/api/health` | Database and ML reachability |
| GET | `/api/system/status` | Backend, database, ML and device status |
| GET | `/api/appliances` | Appliance inventory |
| GET | `/api/appliances/{id}/live` | Latest reading and metadata |
| GET | `/api/appliances/{id}/readings?hours=24&source=SIMULATOR` | Reading history |
| GET | `/api/appliances/{id}/analytics?hours=24` | Energy delta, tariff estimate, peak power and hourly profile |
| GET | `/api/appliances/{id}/ai` | Actual series, ML reachability, anomaly events (24 h) and detector state; forecast scoring is explicitly unavailable |
| GET | `/api/appliances/{id}/anomalies?hours=24` | Anomaly episodes (max 200, newest first) and detector state; 404 for unknown appliance |
| GET | `/api/appliances/{id}/recommendations` | Active advisory list |
| POST | `/api/recommendations/{id}/dismiss` | Dismiss advisory |
| POST | `/api/recommendations/{id}/commit` | Commit advisory only; reward-eligible commit is rejected |
| GET | `/api/wallet` | Ledger balance and rows |
| GET | `/api/store/items` | Virtual reward items |
| POST | `/api/devices/{id}/commands` | Queue command; not proof of physical execution |
| POST | `/api/device-readings` | Device ingestion; requires `X-Device-Key`. Response: `accepted`, `duplicate`, `commands`, and (new readings only) `anomaly` = `{warmingUp, anomalous, robustZ, threshold, leadingFeature, windowSamples}` |
| POST | `/api/simulator/tick?count=1` | Insert clearly labelled simulator readings |

Live readings/history use REST polling every 2 seconds; no WebSocket/SSE is used for the browser.

Ingestion fields: `device_id`, `boot_id`, `seq`, `ts_epoch_ms`, `age_ms`, `voltage`, `current`, `power`, `energy_wh`, `frequency`, `power_factor`, `relay_on`, optional `fault_code`, `rssi`, optional `source_hint`. Validation limits follow BUILD_SPEC. Duplicate `(device_id, boot_id, seq)` returns `duplicate=true`.

## Known gaps
JWT registration/login and user ownership, full device provisioning with one-time key display, SHA-256 device-key storage for non-simulator devices, full command delivery/acknowledgement, server-side reward verification/redemption, minute-bucket aggregation/scoring, anomaly-event persistence, and the full requested API surface are not yet implemented. This is not a security-hardened deployment.
