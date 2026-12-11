from fastapi.testclient import TestClient

from app.main import app


def test_health_reports_saved_models():
    with TestClient(app) as client:
        body = client.get("/health").json()
    assert body["models_loaded"] == 4
    assert set(body["available_appliances"]) == {"fridge", "laptop", "iron"}


def test_models_endpoint_lists_artifacts():
    with TestClient(app) as client:
        models = client.get("/models").json()
    assert "fridge_next_minute" in models
