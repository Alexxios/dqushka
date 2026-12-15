from fastapi.testclient import TestClient

from dq_profile.main import create_app


def test_probes_follow_instance_lifespan():
    app = create_app()
    assert app.state.ready is False
    with TestClient(app) as client:
        for route, status in (("live", "ok"), ("ready", "ready")):
            response = client.get(f"/health/{route}")
            assert response.status_code == 200
            assert response.json() == {"status": status}
        app.state.ready = False
        assert client.get("/health/ready").status_code == 503
        assert client.get("/health/live").status_code == 200
    assert app.state.ready is False


def test_http_contract_contains_only_probes():
    paths = create_app().openapi()["paths"]
    assert {route: set(operations) for route, operations in paths.items()} == {
        "/health/live": {"get"},
        "/health/ready": {"get"},
    }
