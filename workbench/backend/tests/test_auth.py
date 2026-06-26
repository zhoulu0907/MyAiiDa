"""TC-AUTH-01..03 + 密码哈希单元。"""

from __future__ import annotations

from app import errors
from app.auth import hash_password, verify_password


def test_password_hash_roundtrip():
    h = hash_password("s3cret")
    assert h != "s3cret"
    assert verify_password("s3cret", h) is True
    assert verify_password("wrong", h) is False


def test_login_success(client):
    resp = client.post("/api/workbench/auth/login", json={"username": "researcher1", "password": "pw-researcher1"})
    assert resp.status_code == 200
    body = resp.json()
    assert body["token"]
    assert body["user"]["username"] == "researcher1"
    assert body["user"]["role"] == "researcher"


def test_login_wrong_password(client):
    resp = client.post("/api/workbench/auth/login", json={"username": "researcher1", "password": "nope"})
    assert resp.status_code == 401
    assert resp.json()["detail"]["code"] == errors.AUTH_INVALID_CREDENTIALS


def test_unauthed_protected_endpoint(client):
    resp = client.get("/api/workbench/me")
    assert resp.status_code == 401
    assert resp.json()["detail"]["code"] == errors.AUTH_REQUIRED


def test_me_with_token(researcher_client):
    resp = researcher_client.get("/api/workbench/me")
    assert resp.status_code == 200
    assert resp.json()["username"] == "researcher1"
