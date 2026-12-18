# Machine learning

| Module | What it does | Report section |
|---|---|---|
| `intelliwatt_ml/data_inspect.py` | Inspects the iAWE archive and channel labels (fridge = ch 3, laptop = ch 7, iron = ch 8) | §7.2 |
| `intelliwatt_ml/prepare.py` | Parses timestamps, drops duplicates / negative power / voltage > 265 V, builds a 60-second grid, splits long gaps | §7.3 |
| `intelliwatt_ml/features.py` | 15 model features: V, I, P, f, PF, hour/dow sin-cos, power lags 1/2/5, rolling mean/std (5), power diff | §7.4 |
| `intelliwatt_ml/train.py` | Chronological train/val/test split, Ridge alpha search, persistence baseline, saves `models/*` | §7.5, App. 4 |
| `intelliwatt_ml/evaluate.py` | Listing G.3: 75/25 chronological split, Ridge vs persistence, skill score | §7.6 |
| `intelliwatt_ml/anomaly.py` | Listing G.2: MAD robust z-score, threshold = max(3.0, P95) | §7.8 |
| `intelliwatt_ml/rewards.py` | Listing G.5: IntelliPoints arithmetic (10 points per verified kWh) | §5.8 |
| `app/main.py` | FastAPI service: `/health`, `/models`, `/predict` from the saved artifacts | §7.13 |

Metrics live in [RESULTS.md](RESULTS.md), generated from the JSON artifacts.

## Running

```powershell
cd ml-service
python -m pip install -r requirements.txt pytest httpx
python -m pytest -q
python -m uvicorn app.main:app --port 8000
```

To retrain, place the iAWE `electricity.tar.gz` under `data/raw/iawe/` (not committed; see the dataset licence),
run `python -m intelliwatt_ml.prepare <archive> data/processed`, then `python -m intelliwatt_ml.train fridge next_minute`.
Paths can be overridden with `INTELLIWATT_DATA_DIR`, `INTELLIWATT_PROCESSED_DIR` and `INTELLIWATT_MODEL_DIR`.

## Integration status

The backend checks the ML service through `/health` and `/models` only. Anomaly detection runs inside the backend
itself with the same MAD rules (see [ANOMALY_DETECTION.md](ANOMALY_DETECTION.md)). Forecast and health scores are
**not** wired end to end, and the dashboard never invents a forecast when scoring is unavailable.

## Known inconsistencies (kept visible on purpose)

* `features.get_feature_names()` lists `interval_kwh`, but `train.py` excludes it, so the saved models use 15 features.
* The methodology note mentions both a 60-second grid and 6-second aggregation; `prepare.py` builds 60-second buckets.
* `evaluate.py` uses the report's simple 75/25 split with alpha = 1.0; the saved artifacts came from `train.py`
  (three-way split, per-appliance alpha of 1 / 0.001 / 100).
* The fridge next-hour target and baseline alignment still need validation before that +59 % is claimed.
