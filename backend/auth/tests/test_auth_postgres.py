import os
from urllib.parse import parse_qs, urlsplit
from uuid import uuid4

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from auth import JMT, google_oauth, router as auth_router, service, userdb
from odi.db import odidb


PG_DSN = os.environ.get("REHEAR_TEST_PG_DSN")


@pytest.fixture(
    params=[
        "sqlite",
        pytest.param("postgres", marks=pytest.mark.skipif(not PG_DSN, reason="REHEAR_TEST_PG_DSN not set")),
    ]
)
def auth_env(request, tmp_path, monkeypatch):
    monkeypatch.setattr(JMT, "SECRET_KEY", "auth-pg-test-secret")
    monkeypatch.setattr(JMT, "ALGORITHM", "HS256")
    monkeypatch.setenv("REHEAR_OATHID", "test-google-client-id")
    monkeypatch.setenv("REHEAR_OATHKEY", "test-google-client-secret")

    tag = uuid4().hex[:10]
    if request.param == "postgres":
        monkeypatch.setenv("REHEAR_DATABASE_URL", PG_DSN)
        monkeypatch.setattr(userdb, "DB_PATH", userdb.DEFAULT_DB_PATH)
        userdb.init_auth_db()
        odidb.init_db(odidb.BASE_DIR / "schema.sql", PG_DSN)
    else:
        monkeypatch.delenv("REHEAR_DATABASE_URL", raising=False)
        monkeypatch.delenv("DATABASE_URL", raising=False)
        auth_db = tmp_path / "auth.db"
        odi_db = tmp_path / "odi.db"
        monkeypatch.setattr(userdb, "DB_PATH", auth_db)
        monkeypatch.setattr(odidb, "DB_PATH", odi_db)
        userdb.init_auth_db()
        odidb.init_db(odidb.BASE_DIR / "schema.sql", odi_db)

    app = FastAPI()
    app.include_router(auth_router.router)
    app.include_router(google_oauth.router)
    try:
        with TestClient(app, base_url="https://rehear.kr") as client:
            yield client, tag, request.param
    finally:
        if request.param == "postgres":
            with userdb.get_connection() as conn:
                conn.execute("DELETE FROM users WHERE email LIKE ?", (f"%-{tag}@%",))
                conn.execute("DELETE FROM imsi_users WHERE email LIKE ?", (f"%-{tag}@%",))
            with odidb.get_conn(PG_DSN) as conn:
                conn.execute("DELETE FROM users WHERE auth_id LIKE ?", (f"legacy-{tag}%",))


def test_email_registration_login_and_duplicate_conflict(auth_env, monkeypatch):
    client, tag, _ = auth_env
    email = f"user-{tag}@example.com"
    other_email = f"other-{tag}@example.com"
    monkeypatch.setattr(service.email_verified, "send_verification_email", lambda _e, _s: "654321")

    assert client.post(
        "/auth/register/send",
        json={"email": email, "password": "Password123!", "name": "Test User"},
    ).json()["success"] is True

    verified = client.post("/auth/register/verify", json={"email": email, "code": "654321"})
    assert verified.status_code == 200
    assert verified.json()["success"] is True
    user_id = verified.json()["data"]["id"]

    # Case-insensitive login
    logged_in = client.post("/auth/login", json={"email": email.upper(), "password": "Password123!"})
    assert logged_in.status_code == 200
    assert logged_in.json()["success"] is True
    assert client.get("/auth/isjwt?key=mainauth").json()["data"]["id"] == user_id

    # Duplicate email update returns 409 on both SQLite and PostgreSQL
    userdb.create_user(other_email, service.sushihash.make_hash("Password123!"), "Other", "2026-12-24", 1)
    conflict = client.put(
        "/auth/user",
        json={"id": user_id, "email": other_email, "password": "Password123!"},
    )
    assert conflict.status_code == 409


def test_google_oauth_login_and_odi_join_without_users_pkey_collision(auth_env, monkeypatch):
    client, tag, _ = auth_env
    google_email = f"guser-{tag}@gmail.com"
    google_sub = f"sub-{tag}"

    class FakeResponse:
        def __init__(self, payload):
            self._payload = payload

        def raise_for_status(self):
            return None

        def json(self):
            return self._payload

    class FakeHttpClient:
        def __init__(self, *args, **kwargs):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return None

        def post(self, url, data=None):
            assert "oauth2.googleapis.com/token" in url
            assert data["code"] == "fake-auth-code"
            return FakeResponse({"access_token": "fake-access-token"})

        def get(self, url, headers=None):
            assert "openidconnect.googleapis.com/v1/userinfo" in url
            return FakeResponse(
                {
                    "sub": google_sub,
                    "email": google_email,
                    "email_verified": True,
                    "name": "Google Tester",
                }
            )

    monkeypatch.setattr(google_oauth.httpx, "Client", FakeHttpClient)

    start = client.get("/auth/google/start?purpose=login&return_to=/", follow_redirects=False)
    assert start.status_code == 307
    state = parse_qs(urlsplit(start.headers["location"]).query)["state"][0]

    cb = client.get(f"/auth/google/callback?state={state}&code=fake-auth-code", follow_redirects=False)
    assert cb.status_code == 303
    assert "google=signed_in" in cb.headers["location"]
    assert "mainauth" in client.cookies
    assert "odi_token" in client.cookies

    me = client.get("/auth/isjwt?key=mainauth")
    assert me.status_code == 200
    auth_id = str(me.json()["data"]["id"])
    odi_profile = odidb.get_user_by_auth_id(auth_id, odidb.DB_PATH)
    assert odi_profile is not None
    assert odi_profile["user_id"].startswith("user_")
    assert odi_profile["auth_id"] == auth_id

    # Re-login with same Google subject reuses both auth user and ODI profile
    start2 = client.get("/auth/google/start?purpose=login&return_to=/", follow_redirects=False)
    state2 = parse_qs(urlsplit(start2.headers["location"]).query)["state"][0]
    cb2 = client.get(f"/auth/google/callback?state={state2}&code=fake-auth-code", follow_redirects=False)
    assert cb2.status_code == 303
    assert client.get("/auth/isjwt?key=mainauth").json()["data"]["id"] == int(auth_id)
    assert odidb.get_user_by_auth_id(auth_id, odidb.DB_PATH)["user_id"] == odi_profile["user_id"]
