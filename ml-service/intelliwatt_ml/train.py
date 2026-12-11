"""
IntelliWatt Model Training Module
Handles training and evaluation of power forecasting models.
"""

import pandas as pd
import numpy as np
import json
import os
from datetime import datetime
from typing import Dict, Tuple, Optional, Any
import logging
from sklearn.preprocessing import StandardScaler
from sklearn.linear_model import Ridge
from sklearn.metrics import mean_absolute_error, mean_squared_error
import joblib

from intelliwatt_ml.features import build
from intelliwatt_ml.paths import PROCESSED_DIR, MODEL_DIR

logger = logging.getLogger(__name__)


def load_processed_data(appliance_name: str, processed_data_dir: str = str(PROCESSED_DIR)) -> pd.DataFrame:
    """
    Load processed data for an appliance.

    Args:
        appliance_name: Name of appliance ('fridge', 'laptop', 'iron')
        processed_data_dir: Directory containing processed data

    Returns:
        DataFrame with processed data and features
    """
    from intelliwatt_ml.features import build

    parquet_path = os.path.join(processed_data_dir, appliance_name, f"{appliance_name}.parquet")
    if not os.path.exists(parquet_path):
        raise FileNotFoundError(f"Processed data not found: {parquet_path}")

    df = pd.read_parquet(parquet_path)
    logger.info(f"Loaded processed data for {appliance_name}: {df.shape}")

    # Build features
    df_features = build(df)
    logger.info(f"Built features: {df_features.shape}")

    return df_features


def create_train_val_test_splits(df: pd.DataFrame,
                                 val_size: float = 0.15,
                                 test_size: float = 0.15,
                                 purge_gap: int = 60) -> Tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    """
    Create chronological train/validation/test splits with purge gap.

    Args:
        df: Input DataFrame sorted by timestamp
        val_size: Fraction for validation set (0.15)
        test_size: Fraction for test set (0.15)
        purge_gap: Number of timestamps to purge between splits (60 buckets = 60 minutes)

    Returns:
        Tuple of (train_df, val_df, test_df)
    """
    n = len(df)
    test_start = int(n * (1 - test_size))
    val_start = int(test_start * (1 - val_size))

    # Apply purge gap
    val_end = max(0, val_start - purge_gap)
    test_end = max(val_end, test_start - purge_gap)

    train_df = df.iloc[:val_end].copy()
    val_df = df.iloc[val_end:test_end].copy()
    test_df = df.iloc[test_end:].copy()

    logger.info(f"Data split - Train: {len(train_df)}, Val: {len(val_df)}, Test: {len(test_df)}")
    logger.info(f"Purge gaps: {purge_gap} buckets ({purge_gap} minutes) between splits")

    return train_df, val_df, test_df


def prepare_features_and_targets(df: pd.DataFrame,
                                 target_horizon: str = "next_minute") -> Tuple[np.ndarray, np.ndarray]:
    """
    Prepare features (X) and targets (y) for modeling.

    Args:
        df: DataFrame with features
        target_horizon: 'next_minute' or 'next_hour'

    Returns:
        Tuple of (X, y) arrays
    """
    # Define feature columns (exclude metadata and target leakage)
    exclude_cols = {
        'timestamp', 'was_missing', 'interval_kwh', 'energy_kwh',
        'volt_amp_reactive', 'volt_amp'  # Extra engineering columns not needed for baseline
    }

    feature_cols = [col for col in df.columns if col not in exclude_cols]
    logger.info(f"Using {len(feature_cols)} features: {feature_cols}")

    X = df[feature_cols].values

    # Create target based on horizon
    if target_horizon == "next_minute":
        # Predict power at t+1 (next bucket)
        y = df['power'].shift(-1).values  # Shift up to predict next value
    elif target_horizon == "next_hour":
        # Predict cumulative energy over next hour (6 buckets ahead)
        # energy_kwh_t+6 - energy_kwh_t gives energy consumed in next 6 buckets
        y = (df['energy_kwh'].shift(-6) - df['energy_kwh']).values
    else:
        raise ValueError(f"Unsupported target_horizon: {target_horizon}")

    # Remove last rows where target is NaN due to shifting
    valid_mask = ~np.isnan(y)
    X = X[valid_mask]
    y = y[valid_mask]

    logger.info(f"Prepared {len(X)} samples for {target_horizon} forecasting")
    logger.info(f"Target stats - mean: {np.mean(y):.4f}, std: {np.std(y):.4f}")

    return X, y


def train_power_model(appliance_name: str,
                      processed_data_dir: str = str(PROCESSED_DIR),
                      model_output_dir: str = str(MODEL_DIR),
                      target_horizon: str = "next_minute",
                      alpha_candidates: list = [0.001, 0.01, 0.1, 1, 10, 100]) -> Dict[str, Any]:
    """
    Train a power forecasting model for an appliance.

    Args:
        appliance_name: Name of appliance ('fridge', 'laptop', 'iron')
        processed_data_dir: Directory containing processed data
        model_output_dir: Directory to save model artifacts
        target_horizon: 'next_minute' or 'next_hour'
        alpha_candidates: List of alpha values to try for Ridge regression

    Returns:
        Dictionary with training results and metrics
    """
    logger.info(f"Training power model for {appliance_name} - {target_horizon} horizon")

    # Load and prepare data
    df = load_processed_data(appliance_name, processed_data_dir)

    # Build features
    df_features = build(df)
    logger.info(f"Built features: {df_features.shape}")

    # Remove rows with NaN values in features (due to lag/rolling window warm-up period)
    # Also remove rows where target will be NaN (handled in prepare_features_and_targets)
    feature_cols = [col for col in df_features.columns if col not in {
        'timestamp', 'was_missing', 'interval_kwh', 'energy_kwh',
        'volt_amp_reactive', 'volt_amp'
    }]

    # Check for NaN in features
    nan_mask = df_features[feature_cols].isna().any(axis=1)
    if nan_mask.any():
        logger.info(f"Removing {nan_mask.sum()} rows with NaN features (warm-up period)")
        df_clean = df_features[~nan_mask].copy()
    else:
        df_clean = df_features.copy()

    logger.info(f"After removing NaN features: {df_clean.shape}")

    # Now split the cleaned data
    train_df, val_df, test_df = create_train_val_test_splits(df_clean)

    # Prepare features and targets
    X_train, y_train = prepare_features_and_targets(train_df, target_horizon)
    X_val, y_val = prepare_features_and_targets(val_df, target_horizon)
    X_test, y_test = prepare_features_and_targets(test_df, target_horizon)

    # Handle case where validation set might be too small after shifting
    if len(X_val) == 0:
        logger.warning("Validation set empty after target shifting, using last portion of train as val")
        split_idx = len(X_train) // 2
        X_val, y_val = X_train[split_idx:], y_train[split_idx:]
        X_train, y_train = X_train[:split_idx], y_train[:split_idx]

    # Preprocessing: Fit scaler on training data only
    scaler = StandardScaler()
    X_train_scaled = scaler.fit_transform(X_train)
    X_val_scaled = scaler.transform(X_val)
    X_test_scaled = scaler.transform(X_test)

    # Model selection: Try different alpha values
    best_val_mae = float('inf')
    best_alpha = alpha_candidates[0]
    best_model = None

    logger.info(f"Trying {len(alpha_candidates)} alpha values: {alpha_candidates}")

    for alpha in alpha_candidates:
        model = Ridge(alpha=alpha, random_state=42)
        model.fit(X_train_scaled, y_train)

        # Validate
        val_pred = model.predict(X_val_scaled)
        val_mae = mean_absolute_error(y_val, val_pred)

        logger.info(f"  Alpha {alpha:>6}: Val MAE = {val_mae:.4f}")

        if val_mae < best_val_mae:
            best_val_mae = val_mae
            best_alpha = alpha
            best_model = model

    logger.info(f"Best alpha: {best_alpha} (Val MAE: {best_val_mae:.4f})")

    # Final evaluation on train, val, test
    train_pred = best_model.predict(X_train_scaled)
    val_pred = best_model.predict(X_val_scaled)
    test_pred = best_model.predict(X_test_scaled)

    # Calculate metrics
    train_mae = mean_absolute_error(y_train, train_pred)
    train_rmse = np.sqrt(mean_squared_error(y_train, train_pred))
    val_mae = mean_absolute_error(y_val, val_pred)
    val_rmse = np.sqrt(mean_squared_error(y_val, val_pred))
    test_mae = mean_absolute_error(y_test, test_pred)
    test_rmse = np.sqrt(mean_squared_error(y_test, test_pred))

    # Calculate persistence baseline (predict last observed value)
    # For next_minute: baseline = power at t
    # For next_hour: baseline = energy_kwh at t+6 - energy_kwh at t (but we don't have future, so use recent average)
    if target_horizon == "next_minute":
        # Persistence: predict current power value
        baseline_train = train_df['power'].iloc[:-1].values  # All but last (to match target shift)
        baseline_val = val_df['power'].iloc[:-1].values
        baseline_test = test_df['power'].iloc[:-1].values

        # Align with predictions (removed last element due to shift in target)
        baseline_train = baseline_train[-len(y_train):] if len(baseline_train) > len(y_train) else baseline_train
        baseline_val = baseline_val[-len(y_val):] if len(baseline_val) > len(y_val) else baseline_val
        baseline_test = baseline_test[-len(y_test):] if len(baseline_test) > len(y_test) else baseline_test
    else:
        # For next_hour, persistence is trickier without future data
        # Use recent average as simple baseline
        baseline_train = np.full_like(y_train, np.mean(y_train))
        baseline_val = np.full_like(y_val, np.mean(y_val))
        baseline_test = np.full_like(y_test, np.mean(y_test))

    # Ensure same length
    min_len = min(len(baseline_train), len(y_train))
    baseline_train = baseline_train[:min_len]
    y_train_align = y_train[:min_len]
    train_pred_align = train_pred[:min_len]

    min_len = min(len(baseline_val), len(y_val))
    baseline_val = baseline_val[:min_len]
    y_val_align = y_val[:min_len]
    val_pred_align = val_pred[:min_len]

    min_len = min(len(baseline_test), len(y_test))
    baseline_test = baseline_test[:min_len]
    y_test_align = y_test[:min_len]
    test_pred_align = test_pred[:min_len]

    # Calculate baseline MAE
    baseline_train_mae = mean_absolute_error(y_train_align, baseline_train)
    baseline_val_mae = mean_absolute_error(y_val_align, baseline_val)
    baseline_test_mae = mean_absolute_error(y_test_align, baseline_test)

    # Calculate relative improvement over baseline
    def relative_improvement(mae, baseline_mae):
        if baseline_mae > 0:
            return (baseline_mae - mae) / baseline_mae * 100
        return 0.0

    train_improvement = relative_improvement(train_mae, baseline_train_mae)
    val_improvement = relative_improvement(val_mae, baseline_val_mae)
    test_improvement = relative_improvement(test_mae, baseline_test_mae)

    # Prepare results dictionary
    results = {
        'appliance': appliance_name,
        'target_horizon': target_horizon,
        'model_type': 'RidgeRegression',
        'best_alpha': best_alpha,
        'n_features': X_train.shape[1],
        'dataset_sizes': {
            'train': len(X_train),
            'validation': len(X_val),
            'test': len(X_test)
        },
        'metrics': {
            'train': {
                'mae': float(train_mae),
                'rmse': float(train_rmse),
                'baseline_mae': float(baseline_train_mae),
                'relative_improvement_percent': float(train_improvement)
            },
            'validation': {
                'mae': float(val_mae),
                'rmse': float(val_rmse),
                'baseline_mae': float(baseline_val_mae),
                'relative_improvement_percent': float(val_improvement)
            },
            'test': {
                'mae': float(test_mae),
                'rmse': float(test_rmse),
                'baseline_mae': float(baseline_test_mae),
                'relative_improvement_percent': float(test_improvement)
            }
        },
        'feature_names': [col for col in df.columns if col not in {
            'timestamp', 'was_missing', 'interval_kwh', 'energy_kwh',
            'volt_amp_reactive', 'volt_amp'
        }],
        'trained_at': datetime.now().isoformat()
    }

    # Save model and scaler
    os.makedirs(model_output_dir, exist_ok=True)
    model_path = os.path.join(model_output_dir, f"{appliance_name}_{target_horizon}_model.pkl")
    scaler_path = os.path.join(model_output_dir, f"{appliance_name}_{target_horizon}_scaler.pkl")
    results_path = os.path.join(model_output_dir, f"{appliance_name}_{target_horizon}_results.json")

    joblib.dump(best_model, model_path)
    joblib.dump(scaler, scaler_path)
    with open(results_path, 'w') as f:
        json.dump(results, f, indent=2)

    logger.info(f"Saved model to {model_path}")
    logger.info(f"Saved scaler to {scaler_path}")
    logger.info(f"Saved results to {results_path}")

    # Log final results
    logger.info(f"=== RESULTS FOR {appliance_name.upper()} ({target_horizon}) ===")
    logger.info(f"Best alpha: {best_alpha}")
    logger.info(f"Train MAE: {train_mae:.4f} (Baseline: {baseline_train_mae:.4f}, Improvement: {train_improvement:+.1f}%)")
    logger.info(f"Val MAE:   {val_mae:.4f} (Baseline: {baseline_val_mae:.4f}, Improvement: {val_improvement:+.1f}%)")
    logger.info(f"Test MAE:  {test_mae:.4f} (Baseline: {baseline_test_mae:.4f}, Improvement: {test_improvement:+.1f}%)")

    return results


def train_all_appliances(processed_data_dir: str = str(PROCESSED_DIR),
                         model_output_dir: str = str(MODEL_DIR),
                         target_horizon: str = "next_minute") -> Dict[str, Dict]:
    """
    Train models for all appliances.

    Args:
        processed_data_dir: Directory containing processed data
        model_output_dir: Directory to save model artifacts
        target_horizon: 'next_minute' or 'next_hour'

    Returns:
        Dictionary mapping appliance names to their training results
    """
    appliances = ['fridge', 'laptop', 'iron']
    results = {}

    for appliance in appliances:
        try:
            logger.info(f"\n{'='*50}")
            logger.info(f"Training {appliance}")
            logger.info(f"{'='*50}")
            results[appliance] = train_power_model(
                appliance_name=appliance,
                processed_data_dir=processed_data_dir,
                model_output_dir=model_output_dir,
                target_horizon=target_horizon
            )
        except Exception as e:
            logger.error(f"Failed to train {appliance}: {e}", exc_info=True)
            results[appliance] = {'error': str(e)}

    return results


if __name__ == "__main__":
    # Configure logging
    logging.basicConfig(
        level=logging.INFO,
        format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
    )

    # Test the module
    import sys
    if len(sys.argv) > 1:
        appliance = sys.argv[1]
        horizon = sys.argv[2] if len(sys.argv) > 2 else "next_minute"
        print(f"Training {appliance} model for {horizon} horizon...")
        results = train_power_model(appliance, target_horizon=horizon)
        print("Training complete!")
        print(json.dumps(results, indent=2))
    else:
        print("Usage: python train.py <appliance> [horizon]")
        print("  appliance: fridge, laptop, or iron")
        print("  horizon: next_minute or next_hour (default: next_minute)")