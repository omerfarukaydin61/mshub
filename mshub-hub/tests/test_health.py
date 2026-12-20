from fastapi.testclient import TestClient

from mshub_hub import __version__
from mshub_hub.app import app


def test_healthz_returns_ok_and_version():
    response = TestClient(app).get("/healthz")
    assert response.status_code == 200
    assert response.json() == {"status": "ok", "version": __version__}
