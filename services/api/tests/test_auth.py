from __future__ import annotations

from pathlib import Path

from fastapi.testclient import TestClient

from app.core.config import settings
from app.main import app
from app.shared.db import get_sqlite_client


def test_local_auth_signup_login_reset_and_persistence(tmp_path: Path, monkeypatch) -> None:
    db_path = tmp_path / "test_prepos.db"
    monkeypatch.setattr(settings, "sqlite_db_path", str(db_path))
    monkeypatch.setattr(settings, "app_env", "development")

    client = TestClient(app)

    # 1. Signup creates user and returns bearer token
    signup_resp = client.post(
        "/auth/signup",
        json={
            "email": "Alice@Example.com",
            "password": "secret123",
            "full_name": "Alice Tester",
        },
    )
    assert signup_resp.status_code == 201, signup_resp.text
    signup_data = signup_resp.json()
    assert signup_data["user"]["email"] == "alice@example.com"
    assert signup_data["user"]["full_name"] == "Alice Tester"
    token = signup_data["access_token"]

    # 2. Duplicate signup fails with 409
    dup_resp = client.post(
        "/auth/signup",
        json={"email": "alice@example.com", "password": "secret123"},
    )
    assert dup_resp.status_code == 409

    # 3. Token works on /auth/me
    me_resp = client.get("/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert me_resp.status_code == 200
    assert me_resp.json()["email"] == "alice@example.com"

    # 4. Wrong password rejected
    bad_login = client.post(
        "/auth/login",
        json={"email": "alice@example.com", "password": "wrongpassword"},
    )
    assert bad_login.status_code == 401

    # 5. Forgot password + reset password flow
    forgot_resp = client.post("/auth/forgot-password", json={"email": "alice@example.com"})
    assert forgot_resp.status_code == 200
    reset_token = forgot_resp.json()["reset_token"]

    reset_resp = client.post(
        "/auth/reset-password",
        json={"token": reset_token, "new_password": "newpassword456"},
    )
    assert reset_resp.status_code == 200

    # Old password fails, new password succeeds
    old_login = client.post(
        "/auth/login",
        json={"email": "alice@example.com", "password": "secret123"},
    )
    assert old_login.status_code == 401

    new_login = client.post(
        "/auth/login",
        json={"email": "alice@example.com", "password": "newpassword456"},
    )
    assert new_login.status_code == 200
    new_token = new_login.json()["access_token"]

    # 6. Refresh token succeeds
    refresh_resp = client.post("/auth/refresh", headers={"Authorization": f"Bearer {new_token}"})
    assert refresh_resp.status_code == 200
    assert refresh_resp.json()["access_token"]

    # 7. Seeded topics, questions, and coding problems exist in SQLite
    db = get_sqlite_client(db_path)
    assert len(db.table("topics").select("id").execute().data) >= 25
    assert len(db.table("questions").select("id").execute().data) >= 20
    assert len(db.table("coding_problems").select("id").execute().data) >= 30

