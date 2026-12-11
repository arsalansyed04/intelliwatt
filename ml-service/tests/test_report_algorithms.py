"""Checks the ML helpers against the worked examples in the project report."""

import json
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from intelliwatt_ml.anomaly import MadAnomalyDetector, robust_z_scores
from intelliwatt_ml.evaluate import ridge_vs_persistence, skill_score
from intelliwatt_ml.features import build, get_feature_names
from intelliwatt_ml.rewards import intellipoints, saved_energy_kwh

MODELS = Path(__file__).resolve().parents[1] / "models"


# --- Table 7.3: robust vs ordinary z-score -------------------------------------------
def test_robust_z_matches_table_7_3():
    z = robust_z_scores([10, 12, 11, 13, 50])
    assert z[-1] == pytest.approx(25.63, abs=0.01)
    assert z[0] == pytest.approx(1.35, abs=0.01)


def test_detector_flags_spike_and_threshold_floor():
    rng = np.random.default_rng(0)
    df = pd.DataFrame({"power": rng.normal(100, 1, 500), "voltage": rng.normal(230, 0.5, 500)})
    det = MadAnomalyDetector().fit(df)
    assert det.threshold_ >= 3.0
    probe = pd.DataFrame({"power": [100.0, 400.0], "voltage": [230.0, 230.0]})
    assert list(det.predict(probe)) == [False, True]
    assert det.leading_feature(probe)[1] == "power"


def test_constant_feature_does_not_divide_by_zero():
    df = pd.DataFrame({"pf": [0.95] * 50, "power": np.arange(50, dtype=float)})
    det = MadAnomalyDetector().fit(df)
    assert np.all(np.isfinite(det.score(df)))


# --- Section 5.8: IntelliPoints --------------------------------------------------------
def test_intellipoints_examples():
    assert intellipoints(2.00, 1.60) == 4
    assert intellipoints(1.20, 1.35) == 0
    assert saved_energy_kwh(1.20, 1.35) == 0.0


def test_intellipoints_half_rounding_behaviour():
    assert intellipoints(0.25, 0.0) == 2            # Python round(2.5) -> 2
    assert intellipoints(0.25, 0.0, rounding="half_up") == 3


# --- Section 7.6: skill score ----------------------------------------------------------
@pytest.mark.parametrize("model,base,expected", [
    (2.8973, 0.3836, -6.553), (1.8797, 1.5186, -0.238), (317.3449, 214.44, -0.480),
])
def test_skill_score_table_7_2(model, base, expected):
    assert skill_score(model, base) == pytest.approx(expected, abs=1e-3)


def test_skill_score_zero_baseline_is_nan():
    assert np.isnan(skill_score(1.0, 0.0))


def test_ridge_vs_persistence_runs_on_features():
    n = 400
    ts = pd.date_range("2013-06-07", periods=n, freq="60s")
    power = 80 + 70 * (np.sin(np.arange(n) / 9) > 0)
    df = pd.DataFrame({"timestamp": ts, "power": power, "voltage": 230.0, "current": power / 230,
                       "frequency": 50.0, "power_factor": 0.9, "interval_kwh": power / 60000})
    feats = build(df).dropna()
    # train.py excludes interval_kwh, leaving the 15 features recorded in the saved artifacts
    X = feats[[c for c in get_feature_names() if c != "interval_kwh"]]
    assert X.shape[1] == 15
    y = feats["power"].shift(-1).dropna()
    out = ridge_vs_persistence(X.loc[y.index], y)
    assert out["n_train"] > out["n_test"] > 0
    assert np.isfinite(out["mae_ridge"]) and np.isfinite(out["mae_persistence"])


# --- Table 7.4: saved artifacts are the ones the report quotes -------------------------
@pytest.mark.parametrize("name,test_mae", [
    ("fridge_next_minute", 2.8973), ("laptop_next_minute", 1.8797),
    ("iron_next_minute", 317.3449), ("fridge_next_hour", 0.000929),
])
def test_saved_artifacts_match_report(name, test_mae):
    res = json.loads((MODELS / f"{name}_results.json").read_text())
    assert res["n_features"] == 15
    assert res["metrics"]["test"]["mae"] == pytest.approx(test_mae, rel=1e-3)
