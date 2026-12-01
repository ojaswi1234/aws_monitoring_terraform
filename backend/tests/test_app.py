import os
import pytest
from app import app as flask_app, CRASH_FLAG


@pytest.fixture
def client():
    flask_app.config["TESTING"] = True
    if os.path.exists(CRASH_FLAG):
        os.remove(CRASH_FLAG)
    with flask_app.test_client() as client:
        yield client
    if os.path.exists(CRASH_FLAG):
        os.remove(CRASH_FLAG)


def test_landing_and_info(client):
    res = client.get("/")
    assert res.status_code == 200
    assert res.get_json()["project"] == "DevOps Self-Healing System"

    info_res = client.get("/api/v1/info")
    assert info_res.status_code == 200
    assert info_res.get_json()["service"] == "python-backend"


def test_health_and_readiness(client):
    h = client.get("/healthz")
    assert h.status_code == 200
    assert h.get_json()["status"] == "ok"

    r = client.get("/readyz")
    assert r.status_code == 200
    assert r.get_json()["ready"] is True


def test_status_metrics_and_infrastructure(client):
    s = client.get("/api/v1/status")
    assert s.status_code == 200
    assert s.get_json()["backend"] == "Flask"

    m = client.get("/api/v1/metrics")
    assert m.status_code == 200
    assert m.get_json()["total_requests"] >= 1

    infra = client.get("/api/v1/infrastructure")
    assert infra.status_code == 200
    assert len(infra.get_json()["instances"]) == 2


def test_crash_and_recover_simulation(client):
    assert client.post("/api/v1/simulate/crash").status_code == 200
    assert client.get("/healthz").status_code == 503
    assert client.get("/readyz").status_code == 503

    assert client.post("/api/v1/simulate/recover").status_code == 200
    assert client.get("/healthz").status_code == 200


def test_404_handler(client):
    res = client.get("/does-not-exist")
    assert res.status_code == 404
    assert res.get_json()["error"] == "Not Found"
