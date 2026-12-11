# IntelliWatt Data Processing Methodology

## Overview
This document describes the data processing pipeline for the iAWE dataset in the IntelliWatt project, covering data preparation and feature engineering stages.

## 1. Data Preparation (`intelliwatt_ml.prepare`)

### Input
- Raw iAWE archive: `data/raw/iawe/electricity.tar.gz`
- Per-channel CSV files: `electricity/1.csv` through `electricity/12.csv`
- Column format: `timestamp,W,VAR,VA,f,V,PF,A`
  - `timestamp`: Unix epoch seconds
  - `W`: Power (watts)
  - `VAR`: Volt-amp reactive
  - `VA`: Volt-amp
  - `f`: Frequency (Hz)
  - `V`: Voltage (volts)
  - `PF`: Power factor
  - `A`: Current (amps)

### Processing Steps

#### 1.1 Data Extraction and Cleaning
- Extract specific channel CSV from archive (channels 3=fridge, 7=laptop, 8=iron)
- Parse timestamps from Unix epoch seconds to datetime objects
- Sort data by timestamp
- Remove duplicate timestamps (keep first occurrence)
- Filter out negative power readings (W < 0)
- Remove voltage readings above 265 V (when voltage column exists)

#### 1.2 Irregular Logging Handling (per BUILD_SPEC Section 9.1a)
The iAWE dataset exhibits irregular logging: timestamps are recorded only when an appliance draws power.

**Gap Analysis Approach:**
- For each appliance channel, determine actual timestamp range from data
- Generate expected 60-second grid covering the entire observed period
- Identify missing buckets (gaps) in the data
- Apply handling rules based on gap duration:
  - **Gaps < 60 minutes**: Impute as 0 W, 0 A, power factor 0
    - Carry forward voltage and frequency values (maximum 60 minutes)
    - Mark as imputed (`imputed=1`)
  - **Gaps ≥ 6 hours**: Treat as unknown (recorder outage)
    - Do not impute values
    - Split time series at these boundaries
    - Mark as unknown (handled implicitly by missing data)

#### 1.3 Resampling to 60-Second Buckets
- Aggregate cleaned data to 6-second intervals using mean
- Calculate energy consumption per bucket:
  - `interval_kwh = power_W × (60/3600) / 1000` = power_W × (1/60) h / 1000
  - Cumulative energy: `energy_kwh = Σ(interval_kwh)`
- Preserve observation counts and missingness metrics for quality tracking

#### 1.4 Output
- Saved as Parquet files: `data/processed/<appliance>/<appliance>.parquet`
- Quality metrics: `data/reports/<appliance>_quality.json`
- Columns in output:
  - `timestamp`: Bucket start time (datetime)
  - `voltage`: Mean voltage (volts)
  - `current`: Mean current (amps)
  - `power`: Mean power (watts)
  - `frequency`: Mean frequency (Hz)
  - `power_factor`: Mean power factor
  - `interval_kwh`: Energy consumed in bucket (kWh)
  - `energy_kwh`: Cumulative energy (kWh)
  - `was_missing`: Boolean indicating if bucket was imputed due to gap < 60 min

## 2. Feature Engineering (`intelliwatt_ml.features`)

### Input
- Processed data from `intelliwatt_ml.prepare`
- Columns: `timestamp`, `voltage`, `current`, `power`, `frequency`, `power_factor`, `interval_kwh`

### Feature Set
The `build()` function computes 16 features using only information available at the end of minute t:

#### 2.1 Raw Measurements (6 features)
- `voltage`: Mean voltage (volts)
- `current`: Mean current (amps)
- `power`: Mean power (watts)
- `frequency`: Mean frequency (Hz)
- `power_factor`: Mean power factor
- `interval_kwh`: Energy consumed in bucket (kWh)

#### 2.2 Time Encoding (4 features)
- `hour_sin`: sin(2π × hour_of_day / 24)
- `hour_cos`: cos(2π × hour_of_day / 24)
- `dow_sin`: sin(2π × day_of_week / 7)
- `dow_cos`: cos(2π × day_of_week / 7)
  - Encodes temporal patterns as circular features to preserve continuity

#### 2.3 Lag Features (3 features)
- `power_lag_1`: Power at t-1 (previous bucket)
- `power_lag_2`: Power at t-2 (two buckets ago)
- `power_lag_5`: Power at t-5 (five buckets ago)
  - Uses shift operations to ensure no look-ahead bias

#### 2.4 Rolling Window Features (2 features)
- `power_roll_mean_5`: Mean power over buckets t-5 to t-1
- `power_roll_std_5`: Standard deviation of power over buckets t-5 to t-1
  - Computed on shifted series to exclude current value (t)

#### 2.5 Derived Features (1 feature)
- `power_diff`: power_t - power_t-1 (change in power from previous bucket)

### Important Properties
- **Train/Serving Parity**: Feature computation is identical for training and inference
- **No Look-Ahead**: All features use only information available at or before time t
- **Warm-up Period**: First 5 buckets have incomplete lag/rolling features (NaN values)
- **Missing Data Handling**: Features are computed as-is; missing power values propagate as NaN

## 3. Data Quality and Validation

### Validation Checks Performed
- Timestamp ordering and duplication detection
- Invalid value filtering (negative power, over-voltage)
- Gap analysis and appropriate handling per specification
- Feature output schema verification
- No look-ahead leakage in lag/rolling window features
- Train/serving feature generation consistency

### Quality Metrics Tracked
- Initial row count per channel
- Duplicate timestamp count
- Negative power reading count
- Over-voltage reading count
- Final cleaned row count
- Bucket-level missingness indicators
- Imputation percentages (for gaps < 60 min)

## 4. Assumptions and Limitations

### Assumptions
1. Channel mapping from `labels.dat` is correct: 3=fridge, 7=laptop, 8=iron
2. Irregular logging follows specification: timestamps only when drawing power
3. Voltage and frequency can be safely carried forward for ≤60 minutes
4. Gaps ≥6 hours indicate recorder outages requiring series splitting
5. Power integration method (mean × duration) is appropriate for energy calculation

### Limitations
1. Does not validate against external ground truth measurements
2. Gap handling thresholds (60 min, 6 hours) are specification-defined
3. Energy calculation assumes constant power within each bucket
4. Processing does not attempt to infer appliance states beyond power measurements

## 5. Usage

### Data Preparation
```python
from intelliwatt_ml.prepare import prepare_all_appliances

results = prepare_all_appliances(
    archive_path="data/raw/iawe/electricity.tar.gz",
    base_output_dir="data/processed"
)
```

### Feature Engineering
```python
import pandas as pd
from intelliwatt_ml.features import build

# Assuming processed data is loaded as DataFrame
processed_df = pd.read_parquet("data/processed/fridge/fridge.parquet")
features_df = build(processed_df)
```

## 6. Reproducibility
- All processing steps are deterministic
- Random seeds are not used in preparation or feature engineering
- Timestamps are handled in UTC with IST offset for display only
- Version control ensures exact reproducibility of processing pipeline

---
*Methodology document generated as part of IntelliWatt P1 Stage B completion*