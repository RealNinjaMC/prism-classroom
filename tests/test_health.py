from fastapi.testclient import TestClient

from prism.app import create_app
from prism.config import load_settings


def test_health_returns_ok(tmp_path):
    app = create_app(load_settings({"PRISM_DATA_DIR": str(tmp_path)}))
    response = TestClient(app).get("/api/health")
    assert response.status_code == 200
    assert response.json()["status"] == "ok"
