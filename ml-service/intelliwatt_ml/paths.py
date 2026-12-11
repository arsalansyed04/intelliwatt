"""Repository-relative default paths.

Every path can be overridden with an environment variable, so the code runs
from any clone location instead of a fixed ``C:\\IntelliWatt`` folder.
"""

import os
from pathlib import Path

# ml-service/intelliwatt_ml/paths.py -> repository root is two levels above ml-service
ML_SERVICE_DIR = Path(__file__).resolve().parents[1]
REPO_ROOT = ML_SERVICE_DIR.parent

DATA_DIR = Path(os.environ.get("INTELLIWATT_DATA_DIR", REPO_ROOT / "data"))
RAW_DIR = DATA_DIR / "raw"
PROCESSED_DIR = Path(os.environ.get("INTELLIWATT_PROCESSED_DIR", DATA_DIR / "processed"))
REPORTS_DIR = DATA_DIR / "reports"
MODEL_DIR = Path(os.environ.get("INTELLIWATT_MODEL_DIR", ML_SERVICE_DIR / "models"))
DOCS_DIR = REPO_ROOT / "docs"
