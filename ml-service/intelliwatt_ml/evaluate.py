"""Ridge regression versus the persistence baseline (Listing G.3 / Section 7.6).

1. rows are kept in time order
2. first 75 % -> train, last 25 % -> test (every test row is in the future)
3. StandardScaler fitted on train only
4. Ridge(alpha) fitted on the scaled train rows
5. persistence forecast = previous power value (``power_lag_1``)
6. skill = 1 - MAE(model) / MAE(persistence)   (> 0 means the model helps)

``train.py`` produced the saved artifacts with a three-way split and
per-appliance alphas; this module is the simple, reproducible core of the method.
"""

from __future__ import annotations

from typing import Dict

import numpy as np
import pandas as pd
from sklearn.linear_model import Ridge
from sklearn.metrics import mean_absolute_error
from sklearn.preprocessing import StandardScaler


def skill_score(mae_model: float, mae_baseline: float) -> float:
    """1 - model/baseline. Returns NaN when the baseline error is exactly zero."""
    if mae_baseline == 0:
        return float("nan")
    return 1.0 - (mae_model / mae_baseline)


def ridge_vs_persistence(X: pd.DataFrame, y: pd.Series, alpha: float = 1.0,
                         train_fraction: float = 0.75) -> Dict[str, float]:
    if "power_lag_1" not in X.columns:
        raise ValueError("X must contain the 'power_lag_1' column for the persistence baseline")
    split_idx = int(len(X) * train_fraction)
    X_train, X_test = X.iloc[:split_idx], X.iloc[split_idx:]
    y_train, y_test = y.iloc[:split_idx], y.iloc[split_idx:]

    scaler = StandardScaler()
    X_train_scaled = scaler.fit_transform(X_train)
    X_test_scaled = scaler.transform(X_test)

    ridge = Ridge(alpha=alpha, random_state=42)
    ridge.fit(X_train_scaled, y_train)
    y_pred_ridge = ridge.predict(X_test_scaled)
    y_pred_persist = X_test["power_lag_1"].to_numpy()

    mae_ridge = float(mean_absolute_error(y_test, y_pred_ridge))
    mae_persist = float(mean_absolute_error(y_test, y_pred_persist))
    skill = skill_score(mae_ridge, mae_persist)
    return {
        "n_train": int(len(X_train)),
        "n_test": int(len(X_test)),
        "mae_ridge": mae_ridge,
        "mae_persistence": mae_persist,
        "skill_score": skill,
        "relative_improvement_percent": float(skill * 100) if not np.isnan(skill) else float("nan"),
    }
