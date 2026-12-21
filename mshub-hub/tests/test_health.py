from mshub_hub import __version__


def test_healthz_returns_ok_and_version(client):
    response = client.get("/healthz")
    assert response.status_code == 200
    assert response.json() == {"status": "ok", "version": __version__}
