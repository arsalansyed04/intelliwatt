"""
IntelliWatt ML Service
FastAPI application for power and energy forecasting.
"""

import os
import json
import logging
from typing import Dict, List, Optional, Any
from datetime import datetime
import numpy as np
import pandas as pd
import joblib
from fastapi import FastAPI, HTTPException
from fastapi.responses import JSONResponse
from pydantic import BaseModel

# Import our ML modules
import sys
sys.path.insert(0, str(__import__('pathlib').Path(__file__).resolve().parents[1]))
from intelliwatt_ml.features import build

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# Initialize FastAPI app
app = FastAPI(
    title="IntelliWatt ML Service",
    description="Power and energy forecasting service for IntelliWatt MVP",
    version="0.1.0"
)

# Global variables for loaded models
loaded_models: Dict[str, Dict] = {}
startup_complete: bool = False

# Pydantic models for request/response
class PredictionRequest(BaseModel):
    appliance: str  # fridge, laptop, or iron
    horizon: str    # next_minute or next_hour
    features: Dict[str, float]  # Feature values for prediction

class PredictionResponse(BaseModel):
    appliance: str
    horizon: str
    prediction: float
    model_used: str
    timestamp: str

class HealthResponse(BaseModel):
    status: str
    timestamp: str
    models_loaded: int
    available_appliances: List[str]
    available_horizons: List[str]

@app.on_event("startup")
async def startup_event():
    """Load models on startup."""
    global loaded_models
    model_dir = os.environ.get("INTELLIWATT_MODEL_DIR", os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "models"))

    if not os.path.exists(model_dir):
        logger.warning(f"Model directory {model_dir} does not exist")
        return

    appliances = ['fridge', 'laptop', 'iron']
    horizons = ['next_minute', 'next_hour']

    for appliance in appliances:
        for horizon in horizons:
            model_path = os.path.join(model_dir, f"{appliance}_{horizon}_model.pkl")
            scaler_path = os.path.join(model_dir, f"{appliance}_{horizon}_scaler.pkl")
            results_path = os.path.join(model_dir, f"{appliance}_{horizon}_results.json")

            if os.path.exists(model_path) and os.path.exists(scaler_path) and os.path.exists(results_path):
                try:
                    model = joblib.load(model_path)
                    scaler = joblib.load(scaler_path)
                    with open(results_path, 'r') as f:
                        results = json.load(f)

                    key = f"{appliance}_{horizon}"
                    loaded_models[key] = {
                        'model': model,
                        'scaler': scaler,
                        'results': results,
                        'feature_names': results.get('feature_names', [])
                    }
                    logger.info(f"Loaded model for {key}")
                except Exception as e:
                    logger.error(f"Failed to load model for {appliance}_{horizon}: {e}")
            else:
                logger.debug(f"Model files not found for {appliance}_{horizon}")

    # Mark startup as complete
    global startup_complete
    startup_complete = True
    logger.info("Startup event completed. Models loaded: %d", len(loaded_models))

@app.get("/health", response_model=HealthResponse)
async def health_check():
    """Health check endpoint."""
    logger.info(f"Health check called. Startup complete: {startup_complete}")
    logger.info(f"Health check called. Loaded models keys: {list(loaded_models.keys())}")
    logger.info(f"Number of loaded models: {len(loaded_models)}")

    appliances = set()
    horizons = set()

    for key in loaded_models.keys():
        if '_' in key:
            appliance, horizon = key.split('_', 1)
            appliances.add(appliance)
            horizons.add(horizon)
            logger.info(f"Processing model key: {key} -> appliance: {appliance}, horizon: {horizon}")

    return HealthResponse(
        status="healthy",
        timestamp=datetime.now().isoformat(),
        models_loaded=len(loaded_models),
        available_appliances=sorted(list(appliances)),
        available_horizons=sorted(list(horizons))
    )

@app.post("/predict", response_model=PredictionResponse)
async def predict(request: PredictionRequest):
    """
    Make a power or energy prediction.

    Args:
        request: PredictionRequest with appliance, horizon, and feature values

    Returns:
        PredictionResponse with prediction value
    """
    # Validate appliance
    if request.appliance not in ['fridge', 'laptop', 'iron']:
        raise HTTPException(status_code=400, detail=f"Invalid appliance: {request.appliance}")

    # Validate horizon
    if request.horizon not in ['next_minute', 'next_hour']:
        raise HTTPException(status_code=400, detail=f"Invalid horizon: {request.horizon}")

    # Check if model is loaded
    model_key = f"{request.appliance}_{request.horizon}"
    if model_key not in loaded_models:
        raise HTTPException(
            status_code=503,
            detail=f"Model for {model_key} not available. Please check if the model has been trained."
        )

    # Get model and scaler
    model_info = loaded_models[model_key]
    model = model_info['model']
    scaler = model_info['scaler']
    feature_names = model_info['feature_names']

    # Prepare feature vector
    try:
        # Create feature array in the correct order
        feature_vector = []
        for feature_name in feature_names:
            if feature_name in request.features:
                feature_vector.append(request.features[feature_name])
            else:
                # If a required feature is missing, raise an error
                raise HTTPException(
                    status_code=400,
                    detail=f"Missing required feature: {feature_name}"
                )

        # Convert to numpy array and reshape
        X = np.array(feature_vector).reshape(1, -1)

        # Scale features
        X_scaled = scaler.transform(X)

        # Make prediction
        prediction = model.predict(X_scaled)[0]

        return PredictionResponse(
            appliance=request.appliance,
            horizon=request.horizon,
            prediction=float(prediction),
            model_used=f"RidgeRegression(alpha={model_info['results'].get('best_alpha', 'unknown')})",
            timestamp=datetime.now().isoformat()
        )

    except Exception as e:
        logger.error(f"Prediction error for {model_key}: {e}")
        raise HTTPException(status_code=500, detail=f"Prediction failed: {str(e)}")

@app.get("/models")
async def list_models():
    """List all loaded models and their performance metrics."""
    models_info = {}
    for key, info in loaded_models.items():
        results = info['results']
        models_info[key] = {
            'appliance': results.get('appliance'),
            'horizon': results.get('target_horizon'),
            'best_alpha': results.get('best_alpha'),
            'test_mae': results.get('metrics', {}).get('test', {}).get('mae'),
            'test_improvement_percent': results.get('metrics', {}).get('test', {}).get('relative_improvement_percent'),
            'n_features': results.get('n_features')
        }
    return models_info

@app.get("/")
async def root():
    """Root endpoint."""
    return {
        "message": "IntelliWatt ML Service",
        "version": "0.1.0",
        "docs": "/docs",
        "health": "/health"
    }

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000)