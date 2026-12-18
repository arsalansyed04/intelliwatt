"""Robust anomaly scoring with the median absolute deviation (MAD).

Implements Listing G.2 / Section 7.8 of the project report:

* per feature: median m, MAD = median(|x - m|), robust scale s = MAD / 0.6745
* if the MAD is ~0 fall back to the standard deviation, and if that is ~0 too, to 1.0
* robust z-score = |x - m| / s; a row's score is the maximum over its features
* decision threshold = max(3.0, 95th percentile of the fitted scores)

Status: offline method for fitting on history. The live version of the same rules runs in the
backend (backend/.../MadScorer.java, AnomalyService.java; see docs/ANOMALY_DETECTION.md).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Iterable, List, Optional

import numpy as np
import pandas as pd

MAD_TO_SIGMA = 0.6745  # upper-quartile point of N(0, 1)
EPS = 1e-6
MIN_THRESHOLD = 3.0
THRESHOLD_PERCENTILE = 95


@dataclass
class MadAnomalyDetector:
    """Fit on (mostly normal) history, then score new rows."""

    feature_columns: Optional[List[str]] = None
    medians_: np.ndarray = field(default=None, repr=False)
    scales_: np.ndarray = field(default=None, repr=False)
    threshold_: float = float("nan")

    def _matrix(self, df: pd.DataFrame) -> np.ndarray:
        cols = self.feature_columns or list(df.columns)
        self.feature_columns = cols
        return df[cols].to_numpy(dtype=float)

    def fit(self, features_df: pd.DataFrame) -> "MadAnomalyDetector":
        x = self._matrix(features_df)
        medians = np.median(x, axis=0)
        abs_deviations = np.abs(x - medians)
        mads = np.median(abs_deviations, axis=0)
        scales = np.where(mads > EPS, mads / MAD_TO_SIGMA, np.std(x, axis=0))
        scales = np.where(scales > EPS, scales, 1.0)
        self.medians_, self.scales_ = medians, scales
        combined = self._combined(x)
        self.threshold_ = max(MIN_THRESHOLD, float(np.percentile(combined, THRESHOLD_PERCENTILE)))
        return self

    def _combined(self, x: np.ndarray) -> np.ndarray:
        z_scores = np.abs(x - self.medians_) / self.scales_
        return np.max(z_scores, axis=1)

    def score(self, features_df: pd.DataFrame) -> np.ndarray:
        """Return the combined robust z-score of every row."""
        if self.medians_ is None:
            raise RuntimeError("Call fit() before score().")
        return self._combined(features_df[self.feature_columns].to_numpy(dtype=float))

    def predict(self, features_df: pd.DataFrame) -> np.ndarray:
        """Return True for rows whose score exceeds the fitted threshold."""
        return self.score(features_df) > self.threshold_

    def leading_feature(self, features_df: pd.DataFrame) -> List[str]:
        """Name of the feature with the largest |z| for each row."""
        x = features_df[self.feature_columns].to_numpy(dtype=float)
        idx = np.argmax(np.abs(x - self.medians_) / self.scales_, axis=1)
        return [self.feature_columns[i] for i in idx]


def robust_z_scores(values: Iterable[float]) -> np.ndarray:
    """Robust z-scores of a 1-D series (used for the worked example in Table 7.3)."""
    x = np.asarray(list(values), dtype=float)
    m = np.median(x)
    mad = np.median(np.abs(x - m))
    scale = mad / MAD_TO_SIGMA if mad > EPS else (np.std(x) if np.std(x) > EPS else 1.0)
    return np.abs(x - m) / scale
