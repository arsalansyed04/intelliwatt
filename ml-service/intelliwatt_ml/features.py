#!/usr/bin/env python3
"""
IntelliWatt Features Module
Computes features from 60-second buckets for training and inference.
"""

import pandas as pd
import numpy as np
from typing import Union
import logging

logger = logging.getLogger(__name__)

def build(df: pd.DataFrame) -> pd.DataFrame:
    """
    Compute 16 features from 60-second buckets using only information
    available at the end of minute t.

    Features:
    - voltage, current, power, frequency, power_factor
    - interval_kwh (energy in the bucket)
    - hour_sin, hour_cos (time of day)
    - dow_sin, dow_cos (day of week)
    - power_lag_1, power_lag_2, power_lag_5 (lagged power)
    - power_roll_mean_5, power_roll_std_5 (rolling mean/std of power)
    - power_diff (power_t - power_t-1)

    Args:
        df: DataFrame with columns ['timestamp', 'voltage', 'current', 'power',
              'frequency', 'power_factor', 'interval_kwh']
              Timestamp should be datetime objects or convertible to datetime

    Returns:
        DataFrame with original columns plus 16 features
    """
    if len(df) == 0:
        return df.copy()

    # Make a copy to avoid modifying the original
    result = df.copy()

    # Ensure timestamp is datetime
    if not pd.api.types.is_datetime64_any_dtype(result['timestamp']):
        result['timestamp'] = pd.to_datetime(result['timestamp'])

    # Sort by timestamp to ensure correct ordering for lag/rolling features
    result = result.sort_values('timestamp').reset_index(drop=True)

    # Basic features (already in data or easily computed)
    # These are assumed to be present in the input data from prepare.py
    # voltage, current, power, frequency, power_factor, interval_kwh

    # Time features
    # hour_sin, hour_cos: encode hour of day as circular features
    hour_of_day = result['timestamp'].dt.hour + result['timestamp'].dt.minute / 60.0
    result['hour_sin'] = np.sin(2 * np.pi * hour_of_day / 24)
    result['hour_cos'] = np.cos(2 * np.pi * hour_of_day / 24)

    # dow_sin, dow_cos: encode day of week as circular features (0=Monday, 6=Sunday)
    day_of_week = result['timestamp'].dt.dayofweek  # 0=Monday
    result['dow_sin'] = np.sin(2 * np.pi * day_of_week / 7)
    result['dow_cos'] = np.cos(2 * np.pi * day_of_week / 7)

    # Lag features: power at previous time steps
    # Using shift(1) for t-1, shift(2) for t-2, shift(5) for t-5
    # These represent power at previous buckets (using only past information)
    result['power_lag_1'] = result['power'].shift(1)
    result['power_lag_2'] = result['power'].shift(2)
    result['power_lag_5'] = result['power'].shift(5)

    # Rolling window features: mean and std of power over last 5 buckets (t-5 to t-1)
    # Using window=5 on the power series, shifted to exclude current value
    rolling_power = result['power'].shift(1).rolling(window=5, min_periods=1)
    result['power_roll_mean_5'] = rolling_power.mean()
    result['power_roll_std_5'] = rolling_power.std()

    # Power difference: power_t - power_t-1
    result['power_diff'] = result['power'] - result['power'].shift(1)

    # Handle NaN values from lagging operations
    # For the first few rows where lags are not available, we'll leave as NaN
    # These will be handled during training/serving (warm-up period)

    logger.debug(f"Computed features for {len(result)} buckets")
    return result

def get_feature_names() -> list:
    """
    Return the list of feature names computed by build().
    """
    return [
        'voltage', 'current', 'power', 'frequency', 'power_factor', 'interval_kwh',
        'hour_sin', 'hour_cos', 'dow_sin', 'dow_cos',
        'power_lag_1', 'power_lag_2', 'power_lag_5',
        'power_roll_mean_5', 'power_roll_std_5',
        'power_diff'
    ]

def get_required_columns() -> list:
    """
    Return the list of column names required as input to build().
    """
    return ['timestamp', 'voltage', 'current', 'power', 'frequency', 'power_factor', 'interval_kwh']

if __name__ == "__main__":
    # Simple test
    import numpy as np
    from datetime import datetime, timedelta

    # Create sample data
    n_samples = 10
    base_time = datetime(2023, 1, 1)
    timestamps = [base_time + timedelta(minutes=60*i) for i in range(n_samples)]

    df = pd.DataFrame({
        'timestamp': timestamps,
        'voltage': np.random.uniform(220, 240, n_samples),
        'current': np.random.uniform(0, 10, n_samples),
        'power': np.random.uniform(0, 2000, n_samples),
        'frequency': np.random.uniform(49, 51, n_samples),
        'power_factor': np.random.uniform(0.8, 1.0, n_samples),
        'interval_kwh': np.random.uniform(0, 0.5, n_samples)
    })

    result = build(df)
    print("Input shape:", df.shape)
    print("Output shape:", result.shape)
    print("Features:", list(result.columns))
    print("\nFirst few rows:")
    print(result.head())