# IntelliWatt Master Build Prompt

How to use: save this whole document as `BUILD_SPEC.md` in an empty workspace, then tell the IDE agent: Read BUILD\_SPEC.md completely, then execute it phase by phase. Do not summarise it first. This prompt is written to the agent in the second person.

---

## 0. Your role and operating rules

You are a senior full-stack, embedded and ML engineer. Build, from an empty repository, a complete working project named IntelliWatt exactly as specified here. You know nothing about any earlier version of IntelliWatt: ignore any previous code, README or guide you may have produced. This document is the single source of truth. MUST means no deviation. Where something is unspecified, choose the simplest robust option and record it in `docs/ASSUMPTIONS.md`.

| Rule | Meaning |
| --- | --- |
| R1 No invented facts | Every number in the README, docs, UI or report is produced by a script from an artifact (model summary JSON, test output). Never type a metric by hand. |
| R2 Verified means run | Mark something VERIFIED in `docs/VERIFICATION.md` only with the command run, the date and a pasted output excerpt. Anything needing the physical rig is marked NOT RUN with a manual checklist. |
| R3 No overclaiming | No static build badges. Never write: production-grade, enterprise-grade, zero mock data, under 100 ms trip, first of its kind, 99% accuracy. |
| R4 Provenance | Every reading, score, recommendation and ledger entry carries a source tag (section 3). |
| R5 Secrets | No Wi-Fi password, device key, JWT secret or DB password is ever committed. Use `*.example` files and a git-ignored local file. |
| R6 Ask rarely | Stop and ask the user only about the open items in section 17. Otherwise proceed and log the assumption. |
| R7 Phases | Work in the phases of section 16. Finish each phase gate before the next. Commit after each phase as `phase N: summary` (run `git init` if needed). |
| R8 Stay small | Build nothing beyond this spec. Forbidden: Docker, cloud services, MQTT, WebSocket, SSE, deep learning, extra microservices. |
| R9 Windows native | Develop for Windows 10/11 with PowerShell scripts. No absolute drive paths such as D:. Paths are relative or come from environment variables. |
| R10 Fix, do not hide | If a test or command fails, fix the root cause. Never weaken or delete a test to make it pass. |
| R11 Docs at the end | Produce every document listed in section 15. |

## 1. The product and its context

IntelliWatt is a per-appliance smart-plug energy monitor. An ESP32 with a PZEM-004T v3 meter measures one appliance, protects it locally with a relay, and sends readings to a Spring Boot backend that stores them in MySQL. A Python FastAPI ML service provides a short-horizon power forecast, an explainable anomaly score and an appliance health score. A rule-based precaution engine suggests actions. A React dashboard shows everything. IntelliPoints are awarded only when the backend verifies, from stored readings, that power really dropped after the user committed to an action.

Context for README and report: B.Tech Project I, School of Computer Science and Engineering, VIT. Guide: Dr. Senthil Kumar A M. Team: Syed Arsalan, Aditya Mishra, Aditya Dwivedi.

The project was presented at Review III as an ESP32-served dashboard with offline ML on synthetic data (bulb, fridge, iron). This build is the final version: real public data for model evaluation, a live backend, API-connected ML, recommendations and rewards. You MUST produce `docs/CHANGES_SINCE_REVIEW_III.md` (section 15) so the change is stated openly.

Non-goals: three-phase metering, billing integration, mobile apps, HTTPS/TLS, multi-tenant admin, OpenADR.

## 2. Fixed technology stack

| Layer | Technology | Notes |
| --- | --- | --- |
| Firmware | Arduino framework for ESP32 (Arduino IDE compatible `.ino`), FreeRTOS tasks | Libraries: PZEM004Tv30 (mandulaj), Adafruit SSD1306, Adafruit GFX, ArduinoJson, WiFi, WebServer, HTTPClient, NTP via configTime |
| Backend | Java 21, Spring Boot 3.3.x, Maven wrapper | Spring Web, Data JPA, Validation, Security, Flyway (+ flyway-mysql), MySQL Connector/J, jjwt 0.12.x, springdoc-openapi 2.x, JUnit 5, H2 in MySQL mode for tests. No Lombok. |
| Database | MySQL 8.0, port 3307, schema `intelliwatt`, utf8mb4 | Migrations in portable SQL so H2 MySQL mode can run them |
| ML service | Python 3.10+, FastAPI, uvicorn, pydantic v2, pandas, numpy, scikit-learn, pyarrow, joblib, pyyaml, pytest, httpx | Port 8000 |
| Frontend | React 19, TypeScript (strict), Vite, Tailwind CSS, react-router-dom, TanStack Query, Recharts, lucide-react, Vitest + React Testing Library | Port 5173, dark theme |
| Ports | Backend 8080, ML 8000, Frontend 5173, MySQL 3307 | Configurable by environment variables |

Live updates use REST polling every 2 seconds. Do not add WebSocket or SSE.

## 3. Global decisions (do not revisit)

1. **Units.** V, A, W, Hz, power factor 0 to 1. Device energy is cumulative Wh; any API field named `*_kwh` is kWh. Time is UTC ISO-8601 with milliseconds in DB and API; the UI displays Asia/Kolkata.
2. **Provenance enum** `DEVICE | SIMULATOR | IMPORT | DEMO`. Only the ingestion endpoint with a valid device key can write DEVICE. The simulator uses its own device record and writes SIMULATOR. The historical importer writes IMPORT. A source can never be changed after insert. Every API object that contains readings, scores, recommendations or ledger rows exposes `source`. The UI shows a badge (DEVICE green, SIMULATOR amber, IMPORT blue, DEMO grey) on every chart and card.
3. **Archetypes** `FLAT | CYCLIC | SPIKE | VARIABLE`. Trained models exist for exactly three keys: `fridge` (CYCLIC), `laptop` (VARIABLE), `iron` (SPIKE). Any appliance without a `model_key` uses the self-baseline path (section 9.6). There is no trained bulb model; a bulb is a FLAT appliance on the self-baseline path.
4. **Time grid.** All ML works on 60-second buckets. Training and serving MUST use identical bucketing (train/serve consistency is a hard requirement). Bucket value: mean of V, I, P, PF, Hz; energy delta in kWh from the cumulative counter.
5. **Determinism.** Random seed 42 everywhere.
6. **Idempotency.** Duplicate device readings are ignored (HTTP 200 with `duplicate=true`). Duplicate reward claims fail on a unique constraint.
7. **Safety wording.** Health score is an analytical indicator, not a safety certification; the UI and docs say so.

## 4. Repository layout (create exactly)

```
intelliwatt/
  README.md  LICENSE  .gitignore  .env.example
  firmware/esp32_pzem_monitor/{esp32_pzem_monitor.ino, config.example.h, README_FLASHING.md}
  backend/{pom.xml, mvnw*, src/main/java/com/intelliwatt/..., src/main/resources/{application.properties, application-local.example.properties, db/migration/V1__schema.sql, V2__seed_reference.sql}, src/test/java/...}
  ml-service/{pyproject.toml or requirements.txt, config/column_mapping.yaml, app/main.py, intelliwatt_ml/{data_inspect.py, prepare.py, features.py, train.py, evaluate.py, inject_faults.py, anomaly.py, forecast.py, health.py, precautions.py, selfbaseline.py, registry.py}, models/, data/{processed,reports}/, tests/}
  frontend/{package.json, vite.config.ts, tailwind.config.*, src/{main.tsx, App.tsx, api/, components/, pages/, hooks/, types/}}
  tools/{simulate_device.py, import_processed_to_mysql.py, seed_demo.py, make_results.py, worked_example.py}
  scripts/{setup.ps1, train-models.ps1, start-all.ps1, stop-all.ps1, seed-demo.ps1, test-all.ps1}
  docs/ (section 15)
```

`models/` is committed (joblib plus summary JSON, small). `data/processed/` is git-ignored except a small `sample/` extract (maximum 2000 rows per appliance). Raw data, `.venv`, `node_modules`, MySQL data, `target/`, `dist/`, `config.h`, `application-local.properties` and `.env` are git-ignored.

## 5. Hardware and firmware

### 5.0 The rig already works: extend the existing sketch, do not rewrite it

This is the one exception to the build-from-scratch rule. The team's physical rig is assembled and working, so firmware is the riskiest part to regenerate. The sketch currently flashed on the rig is the baseline, and where sections 5.2 and 5.3 differ from it, the existing behaviour wins unless a delta below says otherwise.

1. The user places the currently flashed sketch in `firmware/backup/` (open item 3). Copy it unchanged to `firmware/esp32_pzem_monitor/esp32_pzem_monitor.ino` and work there. If no sketch is present, stop and ask. Never write firmware from scratch.
2. Do not change what already works: the pin map, protection thresholds and latch behaviour, OLED screens, LED meanings and the local dashboard page.
3. Apply only these deltas, in this order. After each one, compile and re-test on the rig (relay on and off, a protection trip and reset, OLED and LEDs) before starting the next.

| Order | Delta | Priority |
| --- | --- | --- |
| D1 | Move Wi-Fi credentials and constants into `config.h` (git-ignored) with a committed `config.example.h` | Must |
| D2 | Post each sample to the backend as in 5.4 and keep the local dashboard working | Must |
| D3 | Execute backend commands (RELAY\_ON, RELAY\_OFF, RESET\_FAULT, SET\_PROTECTION) and acknowledge their ids | Must |
| D4 | NTP sync with `ts_epoch_ms`, plus `age_ms` for replayed samples | Must |
| D5 | Require `X-Local-Token` on the local state-changing endpoints | Should |
| D6 | Outage ring buffer (capacity from 5.3, or the largest size that fits comfortably in RAM) | Should |
| D7 | Relay OFF at boot | Only if the user approves, because it changes working behaviour |
| D8 | Split into two FreeRTOS tasks (5.2) | Last, only if D1 to D7 are stable and time remains |

4. If D8 is not done, keep protection responsive anyway: set the HTTP timeout to 800 ms, post at most once every 2 s, and skip posting for 10 s after a failed post. State the resulting worst-case protection latency honestly in `docs/FIRMWARE.md`, and do not use the one-polling-cycle wording of 5.3 in that case.
5. Record the baseline sketch version, the delta list and each rig re-test in `docs/VERIFICATION.md`. Rig tests stay NOT RUN until the user confirms them.

### 5.1 Fixed pin map (do not change)

| Function | ESP32 GPIO |
| --- | --- |
| PZEM-004T v3 UART2: ESP32 RX2 from PZEM TX / ESP32 TX2 to PZEM RX | 16 / 17, 9600 baud |
| OLED SSD1306 128x64 I2C, address 0x3C: SDA / SCL | 21 / 22 |
| Relay module IN, active-HIGH (HIGH closes the load circuit) | 26 |
| LEDs: green / blue / red | 32 / 33 / 25 |
| Push button (manual relay toggle, active-low with internal pull-up) | `BUTTON_PIN`, default 27. OPEN ITEM: the real pin is unconfirmed; keep it a named constant in `config.example.h` and flag it in the README. |

Power path: AC mains, then fuse, then PZEM (voltage tap and CT on the live wire), then relay, then the socket. A 5 V AC-DC supply feeds the ESP32 and PZEM electronics. Document a wiring diagram in `docs/HARDWARE.md` that uses these exact pins (a previous diagram wrongly showed the relay on GPIO4).

Safety text MUST appear in `docs/HARDWARE.md`: demonstrate mains only inside an enclosure with no exposed conductors, with an inline fuse and a second person present; the CT clamps the live conductor only.

### 5.2 Architecture of the firmware

Two FreeRTOS tasks so that network trouble can never delay protection:

- **Measurement and protection task (core 1).** Every 1000 ms: read the PZEM (voltage, current, power, energy, frequency, power factor). Evaluate protection immediately after each read. Write the sample into a ring buffer. Drive LEDs and the relay.
- **Network task (core 0).** Maintain Wi-Fi, NTP, the local web server and HTTP posting. Drain the ring buffer oldest first. A blocking HTTP call is allowed here only.

Shared state (latest sample, relay state, fault latch, config) is guarded by a mutex or atomics. Only the measurement task and the explicit relay commands may change the relay pin.

### 5.3 Behaviour (MUST)

- **Protection defaults:** trip when current > 5.0 A, power > 1000 W, voltage < 180 V or voltage > 260 V. Limits are runtime-configurable (local endpoint and backend command) within hard compile-time maxima in `config.example.h`.
- **Trip:** drive the relay LOW, latch the fault with a reason code (`OVERCURRENT`, `OVERPOWER`, `UNDERVOLTAGE`, `OVERVOLTAGE`), light the red LED, show it on the OLED. The relay cannot be turned on until the fault is reset by the local `/reset` endpoint, the button held 3 seconds, or the backend command `RESET_FAULT`.
- **Latency statement:** protection is evaluated once per 1 s polling cycle, so the trip happens within one polling cycle plus the PZEM read time. Do not state any figure below that in any document.
- **NaN or read failure:** count it as a communication error, not an electrical fault. After 5 consecutive failures show `PZEM COMM` on the OLED and set the status flag; do not change the relay.
- **Boot state:** relay OFF at boot. It turns on only by explicit user action (button, local endpoint, backend command). This avoids re-energising an iron after a power cut.
- **Warm-up of the self-test:** compile flag `SIMULATE_PZEM` replaces the PZEM read with a synthetic generator (values stated as simulated on the OLED, payload `source_hint=SIM`). It lets the network path be tested without mains.
- **OLED:** cycle three screens every 3 s: (1) V, I, P; (2) energy Wh, PF, Hz; (3) relay state, fault reason, Wi-Fi IP, backend status.
- **LEDs:** green pulses on each valid reading, blue solid while Wi-Fi is connected, red solid while a fault is latched.
- **Ring buffer:** capacity 600 samples (struct, not JSON), overwriting the oldest when full. After an outage, drain at most 20 samples per network cycle without blocking measurement.
- **Time:** sync NTP once Wi-Fi is up (`configTime`, UTC). Each sample stores `ts_epoch_ms` if NTP was synced, else 0, plus a monotonic `uptime_ms`.
- **Local web server** (port 80, for bench use; the 3-endpoint design shown at Review III): `GET /` minimal HTML status page, `GET /api/data` latest sample as JSON, `GET /relay?state=on|off`, `GET /reset`, `GET /protection?i=&p=&vmin=&vmax=`. Every state-changing call requires header `X-Local-Token` equal to `LOCAL_API_TOKEN` from config. Plain HTTP on a trusted LAN is a documented limitation.
- **Config (`config.h`, git-ignored; `config.example.h` committed):** Wi-Fi SSID and password, backend base URL, `DEVICE_KEY`, `DEVICE_ID`, `LOCAL_API_TOKEN`, `BUTTON_PIN`, protection limits and maxima, `RING_CAPACITY`.

### 5.4 Backend protocol

The device calls `POST {backend}/api/device-readings` with header `X-Device-Key`, one sample per call, HTTP timeout 2500 ms. Fields:

| Field | Type | Meaning |
| --- | --- | --- |
| device\_id | string | Matches `devices.external_id` |
| boot\_id | integer | Random 32-bit value generated at each boot |
| seq | integer | Increments by 1 per sample within a boot |
| ts\_epoch\_ms | integer | NTP epoch of the sample, 0 if not synced |
| age\_ms | integer | Milliseconds between sampling and sending (used for buffered replay when ts\_epoch\_ms is 0) |
| voltage, current, power, frequency, power\_factor | number | PZEM values |
| energy\_wh | number | Cumulative energy counter, Wh |
| relay\_on | boolean | Current relay state |
| fault\_code | string or null | Latched fault reason |
| rssi | integer | Wi-Fi signal |

The response contains `accepted`, `duplicate` and an optional `commands` array. Each command has `id` and `type` in `RELAY_ON | RELAY_OFF | RESET_FAULT | SET_PROTECTION` plus parameters. The device executes commands in order and acknowledges the ids in its next sample as `acked_command_ids`. Do not execute `RELAY_ON` while a fault is latched; acknowledge it as rejected (`rejected_command_ids`).

`firmware/.../README_FLASHING.md` MUST cover: library versions actually used, board selection, copying `config.example.h` to `config.h`, the known problem that starting the debugger can break Wi-Fi, and a bench test using `SIMULATE_PZEM`.

## 6. Database (Flyway V1, portable SQL)

Use DOUBLE for measurements, `DATETIME(3)` in UTC for time, and enums as VARCHAR with CHECK-style validation in code. Thirteen tables:

| Table | Key columns and rules |
| --- | --- |
| users | id, email (unique), password\_hash (BCrypt), display\_name, role (USER or ADMIN), created\_at |
| devices | id, external\_id (unique), name, key\_hash (SHA-256 hex of the device key), source\_type (DEVICE or SIMULATOR), user\_id, last\_seen\_at, last\_boot\_id |
| appliances | id, user\_id, device\_id, name, archetype, model\_key (nullable: fridge, laptop, iron), standby\_candidate (boolean), rated\_power\_w, created\_at |
| energy\_readings | id, device\_id, appliance\_id, ts, boot\_id, seq, voltage, current, power, energy\_wh, frequency, power\_factor, relay\_on, fault\_code, source, created\_at. UNIQUE (device\_id, boot\_id, seq). INDEX (appliance\_id, ts) |
| minute\_buckets | id, appliance\_id, bucket\_start, n\_samples, voltage, current, power, power\_factor, frequency, energy\_kwh, source. UNIQUE (appliance\_id, bucket\_start) |
| ml\_scores | id, bucket\_id (unique), appliance\_id, forecast\_power\_next\_w, forecast\_energy\_next\_hour\_kwh (nullable), anomaly\_score, threshold, is\_anomaly, severity, leading\_feature, explanation, model\_source (TRAINED or SELF\_BASELINE), model\_version, source |
| anomaly\_events | id, appliance\_id, start\_ts, end\_ts, max\_severity, severity\_band, leading\_feature, is\_open, source |
| health\_snapshots | id, appliance\_id, ts, score, window\_hours, event\_count, source |
| recommendations | id, appliance\_id, rule\_id, title, evidence, priority, status (ACTIVE, COMMITTED, VERIFIED, FAILED, EXPIRED, DISMISSED), reward\_eligible, baseline\_power\_w, target\_w, projection\_hours, committed\_at, verify\_until, resolved\_at, source |
| reward\_ledger | id, user\_id, recommendation\_id (nullable), type (EARN or REDEEM), points (negative for REDEEM), energy\_saved\_kwh, money\_saved\_inr, idempotency\_key (UNIQUE), source, note, created\_at |
| reward\_items | id, name, cost\_points, active |
| device\_commands | id, device\_id, type, params\_json, status (PENDING, SENT, ACKED, REJECTED), created\_at, acked\_at |
| import\_jobs | id, appliance\_id, source, file\_ref, rows\_imported, created\_at |

V2 seeds three virtual reward items (Eco badge 100 points, Dashboard theme 250, Plant-a-tree pledge (virtual) 500). Label them virtual in the UI; they have no monetary value.

## 7. Backend

Packages under `com.intelliwatt`: `controller`, `service`, `repository`, `entity`, `dto`, `security`, `config`, `ml` (HTTP client to the ML service), `scheduler`. Use DTOs, never expose entities. Errors use one JSON shape: timestamp, status, error, message, path.

### 7.1 Security

- Users: register and login return a JWT (HS256, 8 hours). Secret from environment `JWT_SECRET` (at least 32 bytes; the app refuses to start without it). Passwords BCrypt. CORS allows only the configured frontend origin.
- Devices: `X-Device-Key` header. The key is 32 random bytes in hex, shown once when the device is created, stored only as a SHA-256 hash, compared in constant time. The simulator is a device with `source_type=SIMULATOR` and its own key.
- Ingestion validation: voltage 0 to 300, current 0 to 100, power 0 to 25000, power factor 0 to 1, frequency 40 to 70. Out of range returns 422 and nothing is stored.
- Timestamp rule: for DEVICE sources use `ts_epoch_ms` if it is within 24 hours of server time, otherwise server time minus `age_ms`. Only SIMULATOR devices may send an explicit `ts` (needed for compressed time, section 11). A DEVICE reading with a client-supplied `ts` field is ignored.

### 7.2 REST API

| Area | Endpoints (all JWT unless noted) |
| --- | --- |
| Auth | POST /api/auth/register, POST /api/auth/login (public), GET /api/me |
| Devices | GET /api/devices, POST /api/devices (returns key once), GET /api/devices/{id}/status, POST /api/devices/{id}/commands (RELAY\_ON, RELAY\_OFF, RESET\_FAULT, SET\_PROTECTION) |
| Ingestion | POST /api/device-readings (device key; response has accepted, duplicate, commands) |
| Appliances | GET, POST, PUT /api/appliances; GET /api/appliances/{id}/live (latest reading, latest score, warm-up progress, device status); GET /api/appliances/{id}/readings?from&to&resolution=raw or minute&source |
| Analytics | GET /api/appliances/{id}/analytics?from&to (kWh total, hourly profile, peak power, cost in INR at tariff, split by source); GET /api/analytics/compare?ids= |
| AI | GET /api/appliances/{id}/ai (score series, forecast versus actual, anomaly events, health score and history, model info with metrics) |
| Recommendations | GET /api/appliances/{id}/recommendations, GET /api/recommendations/{id}, POST /api/recommendations/{id}/commit, POST /api/recommendations/{id}/dismiss |
| Rewards | GET /api/wallet (balance, subtotals by source, ledger), GET /api/store/items, POST /api/store/redeem |
| System | GET /api/system/status (backend, DB, ML reachable, device last seen, model versions) |

OpenAPI UI at `/swagger-ui.html`. Device status is OFFLINE when `last_seen_at` is older than 180 seconds.

### 7.3 Schedulers (Spring `@Scheduled`)

1. **BucketService (every 10 s).** Finalise 60 s buckets older than 65 s. A late buffered reading inside the last 15 minutes triggers an upsert of its bucket and a re-score of that bucket.
2. **ScoringService.** For each new bucket with at least 6 contiguous prior buckets, call ML `/v1/score` with the last 12 buckets plus appliance `model_key` and archetype; store the result; group consecutive anomalous buckets into one `anomaly_event` (close after 2 normal buckets). Every 5 minutes call `/v1/health` with the last 24 hours of events and store a snapshot.
3. **PrecautionService (every 30 s).** Call ML `/v1/precautions` with the latest state; upsert at most one ACTIVE recommendation per (appliance, rule); mark EXPIRED when the trigger has been false for 5 minutes and the item is not COMMITTED.
4. **RewardVerificationService (every 2 s, section 8.2).** Server-side only.

Precaution rules live only in the ML service; the backend never duplicates them. If the ML service is unreachable, the backend records `ml_status=OFFLINE`, keeps serving the last stored results, and the UI shows an amber banner: ML service offline, showing last known results.

## 8. Precautions and IntelliPoints

### 8.1 Rule library (implemented in `intelliwatt_ml/precautions.py`)

Thresholds are named constants in one config block and listed in `docs/ML.md`. The action for reward-eligible rules is: switch the appliance off with the IntelliWatt relay (dashboard button or device button). The wall socket upstream of the meter must NOT be the verification path, because cutting power upstream of the PZEM stops the measurements that verification depends on.

| Rule | Applies to | Trigger | Verification target | Reward |
| --- | --- | --- | --- | --- |
| R1 CHARGER\_DISCONNECTED | standby\_candidate appliances (laptop) | Power below 1.0 W for at least 10 s after a 5-minute median of 5 W or more | median power at most 0.2 W | yes, projection 24 h |
| R2 STANDBY\_DRAW | standby\_candidate | Median power between 1.0 and 15 W over 10 min and (max minus min) below 3 W | median power at most 0.2 W | yes, projection 24 h |
| R3 FRIDGE\_DUTY\_HIGH | CYCLIC | Duty cycle over 6 h (fraction of minutes with power above half the training 90th percentile) above 1.3 times the training duty cycle | none (advisory: check door seal, coils, placement) | no |
| R4 IRON\_LEFT\_ON | SPIKE | Power above 300 W for at least 80% of the last 20 min | median power at most 5 W | yes, projection 1 h |
| R5 ANOMALY\_REVIEW | any | An open anomaly event with band HIGH or CRITICAL | none (advisory: inspect appliance) | no |
| R6 VOLTAGE\_OUT\_OF\_RANGE | any | 5-minute median voltage below 200 V or above 250 V | none (advisory) | no |

Ranking: priority = base\_priority x (1 + min(evidence\_strength, 1)) with base priorities R5 90, R4 80, R1 70, R2 60, R3 50, R6 40. Return at most the top 3. Each recommendation carries a plain-language evidence sentence with real numbers from the readings (no templated figures).

### 8.2 Reward verification and ledger (backend, server-side)

- `POST /api/recommendations/{id}/commit` sets status COMMITTED, stores `committed_at`, `baseline_power_w` (median power of the 60 s before the rule fired) and `verify_until = now + VERIFY_WINDOW_SECONDS`. It is idempotent. The frontend only displays a countdown and polls status; it never declares success.
- `VERIFY_WINDOW_SECONDS` defaults to 10 for demos and is documented as a demo setting; the documented realistic value is 600.
- Verification: take readings in the window; require at least 80% of the expected samples, otherwise extend up to 3 times the window and then mark FAILED (device offline). Success if the rule target holds (median power at or below target) and the drop from baseline is at least `MIN_DELTA_W` (default 0.3 W).
- Formulas: `delta_p = max(0, baseline_power_w - after_power_w)`; `energy_saved_kwh = min(delta_p x projection_hours / 1000, MAX_ENERGY_SAVED_KWH_PER_ACTION)` with the cap default 2.0; `money_saved_inr = energy_saved_kwh x TARIFF_INR_PER_KWH` (default 8.00); `points = max(1, floor(energy_saved_kwh x POINTS_PER_KWH))` with 100 points per kWh. Tiny savings yield tiny points; do not inflate them.
- Test vector (MUST be a unit test and printed by `tools/worked_example.py`): baseline 40 W, after 0.5 W, 24 h projection gives energy 0.948 kWh, money 7.58 INR, points 94.
- Anti-abuse: one reward per recommendation (unique ledger key `TX_<userId>_<recommendationId>` in one DB transaction); cooldown of 6 hours per (appliance, rule); daily cap of 1000 points per user; REDEEM entries are negative and the balance is the ledger sum, never below zero.
- Provenance: SIMULATOR and IMPORT rewards are credited but flagged. The wallet shows subtotals Device versus Simulated and a line stating that simulated points are not real savings.

## 9. ML service (`ml-service/`)

Stateless FastAPI service: it reads `models/` at startup and never touches the database.

### 9.1 Data (use ONLY the project's own local archive)

- Raw input is a local archive whose path comes from environment variable `INTELLIWATT_RAW_ZIP`. It is a smart-meter dataset with per-channel CSV files; earlier notes say channels `3.csv`, `7.csv`, `8.csv` are a refrigerator, a laptop and an electric iron. Do not download anything and never fabricate or synthesise data for training or evaluation.
- `intelliwatt_ml.data_inspect` lists archive members, headers, row counts (streaming), time ranges, sampling intervals and any README or metadata inside the archive, and writes `data/reports/inspection.json` and `docs/DATA_PROVENANCE.md`.
- **Dataset identity and channel-to-appliance mapping MUST come from evidence inside the archive.** Earlier project documents named two different dataset families for this data, so do not guess. If the archive itself does not establish the dataset name, its citation and which channel is which appliance, write UNCONFIRMED in `docs/DATA_PROVENANCE.md` and stop to ask the user (open item 1).
- `config/column_mapping.yaml` maps source columns to canonical names (timestamp, voltage, current, power, energy, frequency, power\_factor) with units. A feature whose source column does not exist is dropped for that appliance and listed in the summary as unavailable. Never invent a column.
- Cleaning (streamed in chunks of 100000 rows, under 4 GB RAM): parse timestamps and record the timezone assumption; sort; drop duplicate timestamps; drop negative power; drop voltage above 265 V when voltage exists. Count rows dropped per reason into `data/reports/<appliance>_quality.json`.
- Resample to 60 s buckets: mean of voltage, current, power, power factor and frequency; `energy_kwh` from the cumulative energy counter difference if the column exists, otherwise integrate power over time (record which method was used). Drop buckets with fewer than 50% of expected samples. A gap longer than 5 minutes splits the series into segments; lags and rolling windows never cross a gap.
- Iron: keep only active periods (buckets with any power above 5 W, with a 5-minute margin). Any appliance with fewer than 500 test rows is labelled EXPLORATORY in every table and no accuracy claim is made for it.
- Output: `data/processed/<appliance>/*.parquet`.

### 9.1a Dataset decision and iAWE handling (added after a literature and data review)

Primary dataset: iAWE (Indian data for Ambient Water and Electricity sensing). Expected archive layout: twelve electricity CSV files in this order: main meter 1, main meter 2, fridge, air conditioner 1, air conditioner 2, washing machine, laptop, iron, kitchen outlets, television, water filter, water motor. Channels 3, 7 and 8 are then fridge, laptop and iron, which matches the earlier notes. Each file has the columns timestamp, W, VAR, VA, f, V, PF, A. This ordering comes from a third-party preprocessing README, so confirm it against the `labels` file in the archive and the iAWE project page before training. If they disagree, stop and ask (open item 1). The earlier guide's UK-DALE and IDEAL attribution has no support in this evidence; treat it as an error unless the archive itself proves otherwise.

Dataset facts to state in the docs, each verified against the iAWE paper or project page: one house in Delhi, about 73 days between May and August 2013, appliance meters at 1 s or 6 s. State in `docs/LIMITATIONS.md` that this is a single household and a single season, so results do not generalise without further datasets. No second dataset is used for the final delivery (extra scope and risk); cross-dataset validation is listed as future work.

Irregular logging, which MUST be handled explicitly: iAWE records timestamps only while an appliance draws power, and the files start and end at different times. Therefore:

1. Do not drop sparse buckets as faulty (this overrides the 50%-of-samples rule above for this dataset). Within each appliance file's own first-to-last timestamp span, treat missing intervals as 0 W and 0 A with power factor 0, carry voltage and frequency forward for at most 60 minutes, and mark those buckets `imputed=1`.
2. A missing interval longer than 6 hours is treated as unknown (recorder outage), not zero: do not fill it, and split the series there.
3. Never impute outside the file's own span.
4. Report the imputed fraction per appliance in the quality report and in `docs/DATA_PROVENANCE.md`. If more than 90% of an appliance's buckets are imputed (expected for the iron), train and evaluate on active periods plus a 5-minute margin and label the result EXPLORATORY as in 9.1.
5. The zero-fill rule relies on the publisher's logging convention, which so far is documented only in a third-party README. Say so in the provenance document.
6. There is no cumulative energy column, so `energy_kwh` is integrated from power. Record the method.

### 9.2 Features (one function, used by training AND serving)

`intelliwatt_ml.features.build(df)` computes these 16 features from 60 s buckets using only information available at the end of minute t: `voltage, current, power, frequency, power_factor, interval_kwh, hour_sin, hour_cos, dow_sin, dow_cos, power_lag_1, power_lag_2, power_lag_5, power_roll_mean_5, power_roll_std_5, power_diff`.

Rolling mean and std use minutes t-5 to t-1 (shifted by one, so the current value is not in its own baseline). `power_diff = power_t - power_{t-1}`. Time features use the dataset's local time as recorded. A bucket needs 5 contiguous prior buckets, so serving needs at least 6 buckets (warm-up). A unit test MUST prove train/serve parity: features computed offline for a series equal features computed through the service for the same series.

Targets: `y_power = power at t+1`; `y_energy_hour = sum of interval_kwh over t+1 to t+60` (rows without 60 complete following buckets are dropped).

### 9.3 Forecast (Ridge regression, scikit-learn)

- Two models per appliance (`power_next_min`, `energy_next_hour`), each a pipeline of StandardScaler (fit on train only) and Ridge. Alpha from the grid 0.001, 0.01, 0.1, 1, 10, 100 chosen by validation MAE.
- Chronological split 70% train, 15% validation, 15% test, with a purge gap of 60 buckets between splits. Random shuffling is forbidden. The deployed model is the one evaluated (no refit on train plus validation).
- Baselines: power persistence (`P(t+1) = P(t)`); energy persistence (the previous 60 minutes of energy).
- Report on test: MAE, RMSE, baseline MAE, relative gain in percent, and a 95% confidence interval for (baseline MAE minus model MAE) using a moving block bootstrap (block length 60, 1000 resamples, seed 42). Verdict text is IMPROVEMENT only if the interval lower bound is above zero, otherwise NOT SIGNIFICANT. Report both honestly, whatever the result.
- Ridge is chosen over Random Forest and LSTM for small data, deterministic fast inference and interpretability. Say this in `docs/ML.md` without claiming it beat other models unless you actually ran the comparison.

### 9.4 Anomaly detection (robust distance, as presented at Review III)

- Feature subset for anomaly scoring (those available): `voltage, current, power, power_factor, power_diff, power_roll_std_5`.
- Fit on train: `center_j = median`, `scale_j = max(1.4826 x MAD_j, floor_j)` with `floor_j = max(1e-6, 0.02 x abs(center_j), 0.01 x (q99_j - q01_j))`. The floor prevents division by zero when MAD is 0 (idle periods).
- Score: `d_t = sqrt(mean_j(((x_j - center_j) / scale_j)^2))`. This is the same as the modified z-score `0.6745 x (x - median) / MAD` aggregated by root mean square; state this equivalence in the docs.
- Threshold: the 95th percentile of `d` on the VALIDATION split. Anomaly if `d_t > threshold`. `severity = max(0, (d_t - threshold) / threshold)`. Bands: below 0.25 LOW, below 1 MEDIUM, below 3 HIGH, otherwise CRITICAL.
- Explanation: leading feature is `argmax_j |z_j|`. The sentence is built from the real numbers, for example: power = 68.2 W is 4.8 robust deviations above the learned median 34.4 W. Never use fixed example numbers.
- Honest limits to document: one global baseline per appliance; cyclic loads are only partly absorbed; the 95th percentile threshold flags about 5% of normal minutes by construction, so the clean-data false-alarm rate is reported, not hidden.

### 9.5 Appliance health score

Input: anomaly events in the last 24 hours (`window_hours` configurable). Each event counts once at its maximum band. `health = clamp(100 - sum(penalty), 0, 100)` with penalties LOW 2, MEDIUM 5, HIGH 12, CRITICAL 25 (named constants). Return the breakdown list. The UI and docs state: analytical indicator, not a safety certification. `docs/CHANGES_SINCE_REVIEW_III.md` explains that the Review III per-reading exponential decay was replaced because it depended on the sampling rate.

### 9.6 Self-baseline path (appliances without a trained model, for example a bulb)

When `model_key` is null or its model is missing: after `SELF_BASELINE_MIN_BUCKETS` (default 30) buckets, compute center and scale (same formulas, same floors) over the most recent up to 360 buckets, and flag when `d_t > SELF_BASELINE_Z_THRESHOLD` (default 4.0, a fixed conservative value because there is no validation split). The forecast is last-value persistence with `forecast_method=PERSISTENCE`. Responses carry `model_source=SELF_BASELINE`; the UI shows Learning baseline (n of 30) until ready. There is no validated accuracy for this path; test it only with synthetic flat series with injected steps and say so.

### 9.7 Evaluation (`evaluate.py`, deterministic, seed 42)

1. **Clean test false-alarm rate:** flagged buckets per 24 hours on untouched test data.
2. **Injected-fault test** on a copy of the TEST frame, injected before features are recomputed, 30 non-overlapping events per type at least 120 buckets apart, never used for training or thresholds:
   - `stuck_on`: for 45 buckets set power to the training 90th percentile (current consistent with power).
   - `spike`: for 3 buckets multiply power by 3.
   - `idle_offset`: for 60 buckets add max(10 W, 10% of the training 90th percentile) to buckets whose power is below 20% of that percentile; skip when no such buckets exist and report the lower event count. Report event-level recall (at least one flagged bucket inside the event window) and median detection delay in buckets. Label it everywhere: synthetic injection into real data, not field validation.
3. Write everything to `models/<appliance>_summary.json`. `tools/make_results.py` renders `docs/RESULTS.md` from those files (R1).

Summary JSON keys: appliance, model\_key, archetype, dataset\_ref, row\_counts, split\_ranges, features\_used, features\_unavailable, alpha, forecast metrics with baselines and confidence intervals, anomaly (center, scale, floor, threshold, feature\_set), false\_alarm\_per\_24h, injected\_eval, duty\_cycle\_train and p90\_power (used by rule R3), library versions, git commit, created\_at, sha256 of the processed files.

### 9.8 Service API (pydantic v2 models)

| Endpoint | Request | Response |
| --- | --- | --- |
| GET /health | none | status, loaded model keys, library versions |
| POST /v1/score | appliance\_id, model\_key or null, archetype, buckets (12 oldest first: ts, voltage, current, power, power\_factor, frequency, energy\_kwh) | ready (boolean), warmup (have, need), forecast\_power\_next\_w, forecast\_energy\_next\_hour\_kwh or null, forecast\_method, anomaly (score, threshold, is\_anomaly, severity, band, leading\_feature, explanation), model\_source, model\_version |
| POST /v1/health | events (start\_ts, end\_ts, max\_severity), now, window\_hours | score, breakdown |
| POST /v1/precautions | appliance (id, archetype, model\_key, standby\_candidate), now, raw (last 10 minutes: ts, power, voltage), buckets (last 6 hours), open\_events | recommendations (rule\_id, title, evidence, priority, reward\_eligible, baseline\_power\_w, target\_w, projection\_hours) |
| POST /v1/models/reload | none | loaded keys |

A gap in the supplied buckets returns `ready=false`, not an error. Unknown `model_key` falls back to the self-baseline path with a warning field.

## 10. Frontend (`frontend/`)

React 19 + TypeScript strict + Vite + Tailwind, dark slate theme with a cyan accent. One centralised API client (`src/api/`) with typed responses; TanStack Query polls live data every 2 s and everything else every 10 s. The frontend contains NO mock or hard-coded data: when there is nothing to show it renders an empty state that says what is missing. Every page has loading, empty and error states. The JWT is kept in `sessionStorage`; a 401 logs the user out.

Global UI elements: provenance badge on every chart and card (colours in section 3); navbar badges for device ONLINE or OFFLINE and ML OK or OFFLINE; an amber banner when the ML service is unreachable; a Learning baseline (n of 30) state when `model_source=SELF_BASELINE` and warming up; a Warming up (n of 6 min) state otherwise; EXPLORATORY labels wherever a model has fewer than 500 test rows; units on every number and axis.

| Page | Contents |
| --- | --- |
| Login / Register | Email and password; shows backend errors plainly |
| Dashboard | Appliance selector; live gauges for V, I, P, PF, Hz; relay state, fault reason and a relay control with a confirmation modal (sends a device command, shows PENDING, SENT, ACKED status); today's kWh and cost in INR; live power line for the last 15 minutes; health tile with the not-a-safety-certification note; top active recommendation |
| Appliances | List, create, edit (name, archetype, model\_key: None, fridge, laptop or iron, standby\_candidate, linked device); device list; create device and show the device key ONCE with a copy button and a warning; RESET\_FAULT button |
| Energy Analytics | Date range and source filter; kWh total, cost, peak power; hourly profile bars; time series; compare appliances |
| AI Insights | Forecast versus actual (forecast plotted at the time it predicts); anomaly score against threshold with events shaded; event table with the generated explanation; health score and history; model card (model\_source, version, test metrics and verdict text copied from the summary JSON via the API, EXPLORATORY flags, injected-fault results labelled synthetic injection) |
| Precautions | Ranked cards with evidence text and either Reward eligible or Advisory (no reward); Commit and Dismiss; after Commit show a countdown computed from the server `verify_until`, poll status, then show Verified (points, kWh, INR) or Failed (reason). The page never decides success itself |
| Wallet | Balance, subtotals Device versus Simulated with the note that simulated points are not real savings, ledger table, store items marked virtual, Redeem |
| System | Status of backend, DB, ML, device last seen, model versions; read-only display of tariff, points per kWh and the verification window with a Demo mode label when it is 10 s; data-source legend; team and course credits |

Tests (Vitest + Testing Library): source badge colours; wallet subtotal rendering; countdown component driven by server time; API error handling and 401 logout; empty states. `npm run lint`, `npm run build` and `npm test` MUST pass.

## 11. Simulator, importer and demo seed (`tools/`)

### 11.1 Device simulator (`simulate_device.py`)

Arguments: `--backend-url`, `--device-key`, `--appliance-id` (or device external id), `--scenario`, `--duration-minutes` (default 30), `--time-scale` (default 1, maximum 30). It prints a banner stating that all data is SIMULATOR.

- It emits simulated 1 Hz samples. Sample timestamps are sent explicitly (allowed only for SIMULATOR devices) and start at `now - duration`, advancing 1 simulated second per sample, so the run ends at about the current time. It posts `time-scale` samples per real second.
- This is the precise bucket rule for section 7.3: a bucket is final when the device's newest sample timestamp passes the bucket end by 5 s, or when wall-clock time passes the bucket end by 65 s (device stalled). The late-reading re-score window (15 minutes) is measured against the device's newest sample timestamp.
- Profiles live in `tools/sim_profiles.yaml` as physical models with small Gaussian noise: fridge (compressor on roughly 140 W for about 15 minutes, off about 30 minutes near 2 W), laptop (charging about 65 W, idle about 0.4 W), iron (thermostat pulsing about 1200 W at roughly 40% duty), bulb (flat about 60 W); voltage about 230 V with noise, power factor per appliance.
- Scenarios: `normal`, `stuck_on`, `spike`, `idle_offset`, `charger_unplugged` (laptop at 65 W for 6 minutes, then 0.4 W), `iron_left_on` (iron active for at least 25 minutes), `duty_stretch` (fridge on-fraction multiplied by 1.6).
- It honours `commands` in ingest responses like the real device: `RELAY_OFF` drives simulated power to 0 W, `RELAY_ON` restores it, `RESET_FAULT` clears a fault, and it acknowledges command ids. This makes the reward loop testable end to end.

### 11.2 Importer (`import_processed_to_mysql.py`)

`--appliance-id --days N` loads the last N days of the processed 60 s data directly into `minute_buckets` with `source=IMPORT` (n\_samples 60), records an `import_jobs` row, then calls the admin endpoint `POST /api/admin/appliances/{id}/rescore` (ADMIN role) so the stored history is scored by the ML service.

### 11.3 Seed (`seed_demo.py`, idempotent, `--reset` supported)

Creates the demo user from `DEMO_EMAIL` and `DEMO_PASSWORD` (documented as demo-only), four appliances (Refrigerator CYCLIC with model fridge; Laptop circuit VARIABLE with model laptop and standby\_candidate; Iron SPIKE with model iron; Bulb (live rig) FLAT with no model), a DEVICE-type rig device and a SIMULATOR-type device, imports 3 days of history for the three modelled appliances, and prints the device keys once.

### 11.4 Smoke test (`tools/smoke_test.py`)

Automated end-to-end run, printing PASS or FAIL per step, with the output pasted into `docs/VERIFICATION.md`: register or login; create device; ingest one reading and observe `duplicate=true` on resend; run `charger_unplugged` at time-scale 30; observe a bucket and an ml\_score; observe an ACTIVE R1 recommendation; commit it; observe the simulator receive RELAY\_OFF; observe VERIFIED and exactly one ledger row with the expected arithmetic; repeat the commit and observe no second reward; stop the ML service and observe ml\_status OFFLINE with last results still served.

## 12. Scripts and configuration

`.env.example` MUST list: MYSQL\_HOST, MYSQL\_PORT=3307, DB\_NAME=intelliwatt, DB\_USER, DB\_PASSWORD, JWT\_SECRET, ML\_BASE\_URL=http://localhost:8000, FRONTEND\_ORIGIN=http://localhost:5173, VERIFY\_WINDOW\_SECONDS=10, TARIFF\_INR\_PER\_KWH=8.00, POINTS\_PER\_KWH=100, MAX\_ENERGY\_SAVED\_KWH\_PER\_ACTION=2.0, MIN\_DELTA\_W=0.3, DAILY\_POINT\_CAP=1000, SELF\_BASELINE\_MIN\_BUCKETS=30, SELF\_BASELINE\_Z\_THRESHOLD=4.0, INTELLIWATT\_RAW\_ZIP, DEMO\_EMAIL, DEMO\_PASSWORD. No real secrets.

PowerShell scripts: `setup.ps1` (check Java 21, Node 18+, Python 3.10+, MySQL 8 on 3307; create venv; install dependencies; copy `.env.example`; create DB and user), `train-models.ps1` (inspect, prepare, train, evaluate, then make\_results), `start-all.ps1` (start MySQL if it is a local instance, then ML, backend, frontend in separate windows; wait for each health URL with a timeout and print which one failed), `stop-all.ps1`, `seed-demo.ps1`, `test-all.ps1` (pytest, `mvnw test`, `npm test`, `npm run lint`, `npm run build`, then writes `docs/test-report.txt`).

## 13. Required tests (minimum)

**ML:** train/serve feature parity; no look-ahead (changing future rows never changes a feature); zero-MAD floor; health arithmetic; each precaution rule fires and does not fire correctly; self-baseline flags an injected step on a synthetic flat series; evaluation is deterministic (two runs identical); API contract tests with httpx; a gap in buckets gives `ready=false`.

**Backend:** ingestion idempotency; validation returns 422; device key stored hashed and wrong key gives 401; JWT required on user endpoints; a DEVICE reading cannot choose its own `ts`; source immutability; bucket aggregation including a late buffered reading; reward test vector (94 points); duplicate commit gives one ledger row; commit with no power drop gives FAILED and with a drop gives VERIFIED; cooldown and daily cap; ML-down behaviour; command queue SENT then ACKED, and RELAY\_ON rejected while a fault is latched.

**Frontend:** the tests in section 10.

## 14. Robustness and security checklist (verify and record)

No secret in git history or files (grep); CORS limited to the frontend origin; BCrypt; constant-time device key compare; unique constraints present; all scheduler jobs catch and log exceptions without stopping; ML timeouts of 3 s with no retry storm; firmware network task cannot block the protection task; relay OFF at boot; the local firmware endpoints require the token; every doc states that traffic is plain HTTP on a trusted LAN.

## 15. Documents to produce (`docs/`)

| File | Content |
| --- | --- |
| README.md (root) | What it is, architecture diagram (mermaid), quick start from a clean clone, ports, what is validated and what is not, provenance legend, team and course credits. No static build badge. |
| ARCHITECTURE.md | Components, data flow, sequence of ingest to score to recommend to reward, failure behaviour table |
| HARDWARE.md and FIRMWARE.md | Parts, pin map, wiring diagram, safety text, firmware tasks, protection behaviour with the polling-cycle latency statement, flashing steps |
| API.md | Exported from OpenAPI plus the ML service API |
| ML.md | Data, features, models, anomaly method, health score, rules with all thresholds, why Ridge, limitations |
| DATA\_PROVENANCE.md | Dataset identity and citation as proven by the archive, channel mapping evidence, cleaning counts |
| RESULTS.md | Generated only by `tools/make_results.py` from the summary JSON files |
| VERIFICATION.md | Every claim with command, date, output excerpt, and status VERIFIED or NOT RUN |
| ASSUMPTIONS.md, LIMITATIONS.md | Choices you made; honest limits (single phase, small iron sample, synthetic injection, plain HTTP, self-baseline unvalidated, projection-based rewards, fixed one-minute grid) |
| DEMO\_RUNBOOK.md | Three tiers: A live rig, B simulator with seeded database, C recorded video; a timed 8-minute script; pre-demo checklist (start the rig at least 10 minutes early for warm-up, VERIFY\_WINDOW\_SECONDS=10, run the seed); what to say about each provenance badge |
| CHANGES\_SINCE\_REVIEW\_III.md | Table of what changed and why (below) |
| VIVA\_QA.md | At least 20 questions with answers grounded in this repo, including the hard ones in section 17 |

`CHANGES_SINCE_REVIEW_III.md` MUST state, quoting the Review III deck only as history: architecture changed from an ESP32-served dashboard with no backend to ESP32, Spring Boot, MySQL, FastAPI and React; data changed from a synthetic 2,160-row set (bulb, fridge, iron) to real public data (fridge, laptop, iron); the synthetic results shown then (MAE 1.82 W bulb, 45.50 W fridge, 299.50 W iron; health 46.7, 76.2, 99.2) are retired and not comparable; the anomaly formula is unchanged but the threshold is now calibrated on the validation split; the forecast split changed from 80/20 to 70/15/15 with a purge gap, a naive baseline and confidence intervals; the health score changed from per-reading exponential decay to a rolling 24-hour event penalty; rewards were planned and are now implemented with server-side verification; firmware gained a two-task design, a 600-sample buffer and a command channel; a circuit diagram that showed the relay on GPIO4 was wrong and the relay is on GPIO26.

Also produce `docs/LITERATURE_MAP.md`, mapping each major decision to evidence. Rules: open and read every paper before citing it; mark any paper you could not open as NOT OPENED; never invent a citation, finding or quote; the report uses one reconciled reference list (the Review III deck lists 17 references, the separate literature review file holds 14). Starting map, each row to be verified by you:

| Decision | Evidence | What to record |
| --- | --- | --- |
| Robust median and MAD scoring instead of mean and standard deviation | Leys, Ley, Klein, Bernard, Licata (2013), Journal of Experimental Social Psychology 49(4), 764-766, doi 10.1016/j.jesp.2013.03.013. It recommends flagging beyond roughly 2.5 MAD, while IntelliWatt calibrates a 95th-percentile threshold on validation data, so state that difference | Paper confirmed to exist |
| Simple statistical detection over GRU or LSTM for periodic appliance loads | Review III reference 9 (Springer, Energy Informatics, 2022, comparison of algorithms on quasi-periodic energy data) | Read before quoting |
| Lightweight per-device anomaly detection | Review III reference 7 (Qaddoori, 2023, IET Wireless Sensor Systems) | Read before quoting |
| Appliance-level forecasting with lagged and time features | Review III reference 10 (Candanedo, Feldheim, Deramaix, 2017, Energy and Buildings 140, 81-97) | Read before quoting |
| Rule-based recommendations | Review III references 12 and 13 (Alsalemi et al., 2023; Meteier et al., 2023) | Read before quoting |
| IntelliPoints reward design | Review III references 15 and 16 (Energies 14(12) 3445, 2021; IJIDeM, 2022) | Read before quoting |
| ESP32 and PZEM metering design | Review III references 3, 4 and 5 | Read before quoting |
| Dataset | iAWE paper (Batra et al., BuildSys 2013; confirm the exact title from the project page); NILMTK paper (Kelly and Knottenbelt) for dataset context | Confirm |
| Isolation Forest | Liu, Ting, Zhou (2008). Review III cited it as the anomaly basis, but the final system uses the MAD distance. State that Isolation Forest was considered and not implemented unless you run a comparison | State honestly |
| Ridge regression | No supporting reference in the Review III list. Justify with data size and validation results only. Hoerl and Kennard (1970) is the classical citation, usable only if you confirm it | Honest gap |

## 16. Phases and gates

| Phase | Work | Gate (all must hold) |
| --- | --- | --- |
| P0 | Scaffold repo, `.gitignore`, `.env.example`, `setup.ps1` | Tool versions printed; setup completes |
| P1 | Data inspect, prepare, features, train, evaluate | Summary JSON per appliance; pytest green; RESULTS.md generated; DATA\_PROVENANCE resolved or open item 1 raised |
| P2 | ML API, precautions, health, self-baseline | pytest and httpx tests green |
| P3 | Flyway schema and backend | `mvnw test` green; curl sequence for auth, ingest, bucket, score works |
| P4 | Simulator, importer, seed, smoke test | `smoke_test.py` all PASS |
| P5 | Frontend | lint, build and tests green; every page exercised with the simulator running |
| P6 | Firmware deltas D1 to D8 on the existing sketch (section 5.0) and hardware docs | Compiles if the toolchain exists, otherwise NOT RUN; each delta re-tested on the rig once the user confirms; pin map identical across code and docs |
| P7 | Docs and viva Q&A | No TODO or placeholder text; every number traceable to an artifact; README works from a clean clone |
| P8 | Final audit | `test-all.ps1` green; VERIFICATION.md filled; forbidden-phrase and secret greps clean |

## 17. Open items (the ONLY things you may ask the user)

1. **Dataset citation and channel mapping**, only if the archive does not prove them.
2. **Push button GPIO** (default 27 until confirmed).

Open item 3 (added): the firmware currently flashed on the rig. The user will provide that sketch, either the original or the updated production version. Do not write firmware from scratch.

Everything else: decide, apply the simplest robust option, and log it in `docs/ASSUMPTIONS.md`.

Hard viva questions your docs must answer honestly: why the gains over the naive baseline are modest; why the iron is exploratory; what the injected-fault test does and does not prove; why rewards use a projection; what the safety trip latency really is; what the self-baseline path cannot claim; what changed since Review III and why.

## 18. Definition of done

A clean clone follows the README to a running dashboard; `test-all.ps1` is green; the smoke test passes; `docs/RESULTS.md` is generated, not typed; a search for the forbidden phrases of rule R3 finds nothing; a search for secrets finds nothing; the relay is on GPIO26 in firmware, docs and diagrams; provenance badges are visible on every chart; and your final message to the user lists what is done, what is VERIFIED with evidence, what is NOT RUN (hardware, anything needing tools you lack), your assumptions, and the open items.
