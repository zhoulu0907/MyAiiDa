"""TC-AIIDA-01 健康检查 / TC-AIIDA-02 profile 加载。"""

from __future__ import annotations


def test_healthz_returns_ok(client):
    # When
    response = client.get("/healthz")
    # Then
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_readyz_reports_loaded_profile(client):
    # When
    response = client.get("/readyz")
    # Then
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "ready"
    assert body["profile"] == "workbench-test"
