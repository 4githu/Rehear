"""HTTP authorization regression using only a disposable SQLite database."""
import sqlite3

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from auth import JMT, router, sushihash, userdb


@pytest.fixture
def accounts(tmp_path, monkeypatch):
    path = tmp_path / "synthetic-users.db"
    monkeypatch.setattr(userdb, "DB_PATH", path)
    monkeypatch.setattr(JMT, "SECRET_KEY", "synthetic-test-only-secret")
    monkeypatch.setattr(JMT, "ALGORITHM", "HS256")
    with sqlite3.connect(path) as db:
        db.execute("CREATE TABLE users (id INTEGER PRIMARY KEY, email TEXT UNIQUE, password_hash TEXT, name TEXT, created_at INTEGER, email_verified INTEGER)")
        db.execute("CREATE TABLE imsi_users (id INTEGER PRIMARY KEY, email TEXT UNIQUE, password_hash TEXT, name TEXT, created_at INTEGER, email_code TEXT)")
    userdb.create_user("one@example.invalid", sushihash.make_hash("Password1!"), "One", 1, email_verified=1)
    userdb.create_user("two@example.invalid", sushihash.make_hash("Password2!"), "Two", 1, email_verified=1)
    app = FastAPI()
    app.include_router(router.router)
    client = TestClient(app)
    first = userdb.get_user("one@example.invalid")
    second = userdb.get_user("two@example.invalid")
    return client, first["id"], second["id"]


def _login(client, email, password):
    response = client.post("/auth/login", json={"email": email, "password": password})
    assert response.status_code == 200 and response.json()["success"]


def test_registration_checks_existing_email_only_after_code_verification(accounts, monkeypatch):
    from auth import service

    client, first, _ = accounts
    with userdb.get_connection() as connection:
        connection.execute("DROP TABLE imsi_users")
        connection.commit()
    monkeypatch.setattr(service.email_verified, "send_verification_email", lambda *_: 763201)
    existing = {"email": " ONE@example.invalid ", "password": "OtherPassword1!", "name": "Other"}
    new = {"email": " NEW@example.invalid ", "password": "NewPassword1!", "name": "New"}
    for registration in (existing, new):
        response = client.post("/auth/register/send", json=registration)
        assert response.status_code == 200
        assert response.json() == {"success": True}

    invalid = client.post("/auth/register/verify", json={"email": existing["email"], "code": "000000"})
    assert invalid.json()["success"] is False
    assert "이미 가입" not in invalid.json()["message"]

    duplicate = client.post("/auth/register/verify", json={"email": existing["email"], "code": "763201"})
    assert duplicate.status_code == 200
    assert duplicate.json()["success"] is False
    assert "이미 가입" in duplicate.json()["message"]
    assert userdb.get_user(user_id=first)["name"] == "One"
    _login(client, "one@example.invalid", "Password1!")

    verified = client.post("/auth/register/verify", json={"email": new["email"], "code": "763201"})
    assert verified.status_code == 200
    assert verified.json()["data"]["id"] == userdb.get_user("new@example.invalid")["id"]
    assert userdb.get_user("new@example.invalid")["email_verified"] == 1
    replay = client.post("/auth/register/verify", json={"email": new["email"], "code": "763201"})
    assert replay.json()["success"] is False
    _login(client, "new@example.invalid", "NewPassword1!")


def test_apple_login_and_explicit_account_link(accounts, monkeypatch):
    from urllib.parse import parse_qs, urlsplit
    from auth import apple

    client, first, _ = accounts
    config = apple.AppleConfig("service", "team", "key", "unused", "https://testserver/auth/apple/callback")
    monkeypatch.setattr(apple.AppleConfig, "from_env", lambda: None)
    assert client.get("https://testserver/auth/apple/status").json() == {"available": False}
    assert client.get("https://testserver/auth/apple/start").status_code == 503
    monkeypatch.setattr(apple.AppleConfig, "from_env", lambda: config)
    identity = {"sub": "apple-first", "email": "one@example.invalid", "email_verified": True}
    exchanges = []

    def exchange(config, code, nonce):
        exchanges.append((code, nonce))
        return identity

    monkeypatch.setattr(apple, "exchange", exchange)

    def begin(link=False):
        response = client.get(f"https://testserver/auth/apple/start?link={str(link).lower()}", follow_redirects=False)
        assert response.status_code == 303
        query = parse_qs(urlsplit(response.headers["location"]).query)
        assert query["response_mode"] == ["form_post"]
        assert query["scope"] == ["name email"]
        return query

    def finish(state):
        return client.post("https://testserver/auth/apple/callback", data={"state": state, "code": "code"}, follow_redirects=False)

    begin()
    assert "login_failed" in finish("wrong-state").headers["location"]
    assert not exchanges
    query = begin()
    assert "account_link_required" in finish(query["state"][0]).headers["location"]
    assert exchanges[-1][1] == query["nonce"][0]

    response = client.post("https://testserver/auth/login", json={"email": "one@example.invalid", "password": "Password1!"})
    assert response.json()["success"]
    query = begin(link=True)
    assert finish(query["state"][0]).headers["location"] == "/"
    client.post("https://testserver/auth/logout")
    query = begin()
    assert finish(query["state"][0]).headers["location"] == "/"
    assert client.get("https://testserver/auth/isjwt?key=mainauth").json()["data"]["id"] == first
    client.post("https://testserver/auth/logout")

    identity.update(sub="apple-new", email="new-apple@example.invalid")
    query = begin()
    assert finish(query["state"][0]).headers["location"] == "/"
    assert userdb.get_user("new-apple@example.invalid")["email_verified"] == 1
    assert client.get("https://testserver/auth/isjwt?key=mainauth").json()["data"]["email"] == "new-apple@example.invalid"


@pytest.mark.parametrize("method", ["put", "delete"])
def test_anonymous_cannot_modify_accounts(accounts, method):
    client, first, _ = accounts
    response = (client.put("/auth/user", json={"id": first, "name": "Intruder"}) if method == "put"
                else client.request("DELETE", f"/auth/user/{first}", json={"password": "Password1!"}))
    assert response.status_code == 401
    assert userdb.get_user(user_id=first)["name"] == "One"


@pytest.mark.parametrize("method", ["put", "delete"])
def test_authenticated_user_cannot_modify_another_account(accounts, method):
    client, first, second = accounts
    _login(client, "one@example.invalid", "Password1!")
    response = (client.put("/auth/user", json={"id": second, "name": "Intruder"}) if method == "put"
                else client.request("DELETE", f"/auth/user/{second}", json={"password": "Password2!"}))
    assert response.status_code == 403
    assert userdb.get_user(user_id=second)["name"] == "Two"


def test_own_profile_update_returns_only_public_fields(accounts):
    client, first, _ = accounts
    _login(client, "one@example.invalid", "Password1!")
    response = client.put("/auth/user", json={"id": first, "name": "Updated"})
    assert response.status_code == 200
    assert response.json() == {"success": True, "message": None, "data": {"id": first, "email": "one@example.invalid", "name": "Updated", "email_verified": True}, "email_verification_required": False}
    assert userdb.get_user(user_id=first)["email_verified"] == 1


def test_email_change_requires_current_password(accounts):
    client, first, _ = accounts
    _login(client, "one@example.invalid", "Password1!")
    response = client.put("/auth/user", json={"id": first, "email": "changed@example.invalid"})
    assert response.status_code == 403
    assert userdb.get_user(user_id=first)["email"] == "one@example.invalid"


def test_email_change_with_password_succeeds_and_resets_verification(accounts):
    client, first, _ = accounts
    _login(client, "one@example.invalid", "Password1!")
    response = client.put("/auth/user", json={"id": first, "email": "changed@example.invalid", "password": "Password1!"})
    assert response.status_code == 200 and response.json()["data"]["email"] == "changed@example.invalid"
    assert userdb.get_user(user_id=first)["email_verified"] == 0


def test_forged_session_cannot_modify_accounts(accounts):
    client, first, _ = accounts
    client.cookies.set("mainauth", "invalid.synthetic.jwt")
    assert client.put("/auth/user", json={"id": first, "name": "Intruder"}).status_code == 401
    assert client.request("DELETE", f"/auth/user/{first}", json={"password": "Password1!"}).status_code == 401
    assert userdb.get_user(user_id=first)["name"] == "One"


def test_own_password_change_requires_current_password(accounts):
    client, first, _ = accounts
    _login(client, "one@example.invalid", "Password1!")
    response = client.put("/auth/user", json={"id": first, "password": "Password1!", "new_password": "Changed1!"})
    assert response.status_code == 200
    assert sushihash.check_hash("Changed1!", userdb.get_user(user_id=first)["password_hash"])
    assert set(response.json()["data"]) == {"id", "email", "name", "email_verified"}


def test_verification_endpoints_never_return_password_hash(accounts, monkeypatch):
    from auth import service
    client, first, _ = accounts
    user = userdb.get_user(user_id=first)
    monkeypatch.setattr(service, "verify_login_code", lambda *_: (True, user))
    monkeypatch.setattr(service, "verify_register_code", lambda *_: (True, user))
    for endpoint in ("/auth/login/verify", "/auth/register/verify"):
        response = client.post(endpoint, json={"email": "one@example.invalid", "code": "synthetic"})
        assert response.status_code == 200
        assert response.json()["data"] == {"id": first, "email": "one@example.invalid", "name": "One"}


def test_own_delete_requires_password_and_removes_only_self(accounts):
    client, first, second = accounts
    _login(client, "one@example.invalid", "Password1!")
    assert client.request("DELETE", f"/auth/user/{first}", json={}).status_code in (403, 422)
    assert client.request("DELETE", f"/auth/user/{first}", json={"password": "wrong"}).status_code == 403
    assert userdb.get_user(user_id=first) is not None
    response = client.request("DELETE", f"/auth/user/{first}", json={"password": "Password1!"})
    assert response.status_code == 200 and response.json() == {"success": True}
    assert userdb.get_user(user_id=first) is None
    assert userdb.get_user(user_id=second) is not None
