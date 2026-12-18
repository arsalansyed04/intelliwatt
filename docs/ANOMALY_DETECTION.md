# Live anomaly detection

The backend scores every new reading as it arrives, using the MAD method from Section 7.8 of the report. The
method is the same as `ml-service/intelliwatt_ml/anomaly.py`, rewritten in Java so it runs on the ingestion path
without calling the ML service.

| File | Role |
|---|---|
| `backend/src/main/java/com/intelliwatt/MadScorer.java` | Pure maths: median, MAD, robust z, threshold |
| `backend/src/main/java/com/intelliwatt/AnomalyService.java` | Per-appliance rolling windows in memory, episode recording |
| `anomaly_events` table (`schema.sql`, Flyway `V3__anomaly_events.sql`) | Stored episodes |

## How a reading is scored

1. Each appliance has a window of its last **120** readings (`intelliwatt.anomaly.window-size`), held in memory.
   It holds three features: **power, current, voltage**.
2. Until the window has **30** readings (`intelliwatt.anomaly.min-samples`), readings are only collected
   (`warmingUp: true`).
3. For each feature in the window: median *m*, MAD = median(|x − m|), scale *s* = MAD / 0.6745.
   If the MAD is ~0 the scale falls back to the standard deviation, then to 1.0.
4. The new reading's score is the largest robust z = |x − m| / s over the three features. That feature is the
   *leading feature*.
5. Threshold = max(3.0, 95th percentile of the window's own scores). Readings that were themselves flagged are left
   out of this percentile, so a burst of spikes cannot raise the bar and hide the next one.
6. The reading is flagged if its score is above the threshold. It then joins the window and the oldest reading
   drops out. Flagged readings stay in the median/MAD baseline (which is robust to them), so a lasting change in
   behaviour becomes the new normal once it fills half the window.

The reading is scored **before** it joins the window, so a spike is never part of its own baseline.

## Why in memory, not database queries

Scoring needs only the recent window, not the history. Keeping it in memory means no database reads per reading.
After a backend restart, each window is refilled once from `energy_readings` (one indexed query per appliance), so
detection continues without a new warm-up.

## Episodes

Consecutive flagged readings form one **episode**: the first inserts a row in `anomaly_events`, later ones extend
it (`end_ts`, `sample_count`, peak score, peak value and leading feature). The first normal reading closes it.
One sustained fault therefore produces one row, not hundreds.

## Where to see it

- `POST /api/device-readings` response: `anomaly` object for the reading just stored.
- `GET /api/appliances/{id}/anomalies?hours=24`: episodes plus the current per-feature median and scale.
- `GET /api/appliances/{id}/ai` and the dashboard's **AI insights** page.

## Limits

- Flags are statistical, not fault diagnoses, and not a safety function: the ESP32's relay trip handles protection.
- Cyclic appliances (fridge compressor, iron thermostat) switching on after a long idle spell can be flagged until the
  window adapts.
- One window per appliance, in one backend process. Several backend instances would each keep their own windows.
- Verified with tests (`MadScorerTest` checks the report's Table 7.3 values; `AnomalyApiTest` runs the full ingestion
  path) and with 100 simulator readings (no false flags) plus a posted 2500 W spike (flagged, z ≈ 81). Not yet run on
  the physical rig.
