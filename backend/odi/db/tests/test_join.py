import os
from uuid import uuid4

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from auth import JMT
from odi.db import odidb, router


PG_DSN = os.environ.get("REHEAR_TEST_PG_DSN")


@pytest.fixture(params=[
    "sqlite",
    pytest.param("postgres", marks=pytest.mark.skipif(not PG_DSN, reason="REHEAR_TEST_PG_DSN not set")),
])
def join_client(request, tmp_path, monkeypatch):
    database = PG_DSN if request.param == "postgres" else tmp_path / "odi.db"
    odidb.init_db(odidb.BASE_DIR / "schema.sql", database)
    connect = odidb.get_conn
    monkeypatch.setattr(odidb, "get_conn", lambda *_: connect(database))
    monkeypatch.setattr(odidb, "ensure_report_schema", lambda *_: None)
    monkeypatch.setattr(JMT, "SECRET_KEY", "odi-join-test-key")
    monkeypatch.setattr(JMT, "ALGORITHM", "HS256")

    account_id = 10**14 + uuid4().int % 10**14
    app = FastAPI()
    app.include_router(router.router)
    with TestClient(app, base_url="https://testserver") as client:
        client.cookies.set("mainauth", JMT.make_jwt(account_id, {"id": account_id}, ["id"]))
        try:
            yield client, account_id
        finally:
            if request.param == "postgres":
                with connect(database) as conn:
                    conn.execute(
                        "DELETE FROM users WHERE user_id = ? OR auth_id = ?",
                        (str(account_id), str(account_id)),
                    )


def join_payload(account_id, nickname):
    return {
        "user_id": account_id,
        "auth_id": account_id,
        "config": {"owner_id": str(account_id), "profile": {"nickname": nickname}},
    }


def test_join_creates_an_independent_user_when_the_account_number_is_occupied(join_client):
    client, account_id = join_client
    occupied_id = str(account_id)
    original_config = {"owner_id": occupied_id, "profile": {"nickname": "Original profile"}}
    odidb.create_user(occupied_id, original_config, auth_id=f"legacy-{account_id}")

    payload = join_payload(account_id, "New profile")
    payload["recent_template"] = {"owner_id": occupied_id, "type": "interview"}
    response = client.post("/db/join", json=payload)
    assert response.status_code == 200, response.text
    joined = response.json()["user"]
    assert joined["user_id"] != occupied_id
    assert joined["auth_id"] == occupied_id
    assert joined["config"]["owner_id"] == joined["user_id"]
    assert joined["recent_template"] == {"owner_id": joined["user_id"], "type": "interview"}
    assert joined["config"]["profile"]["nickname"] == "New profile"
    assert client.get("/db/me").json()["user"] == joined
    assert client.post("/db/login", json={"auth_id": account_id}).json()["user"] == joined

    repeated = client.post("/db/join", json=join_payload(account_id, "Replacement profile"))
    assert repeated.status_code == 200, repeated.text
    assert repeated.json()["user"] == joined
    original = odidb.get_user(occupied_id)
    assert original["auth_id"] == f"legacy-{account_id}"
    assert original["config"] == original_config


def test_join_reuses_the_linked_legacy_profile(join_client):
    client, account_id = join_client
    legacy_id = str(account_id)
    original_config = {"owner_id": legacy_id, "profile": {"nickname": "Existing profile"}}
    odidb.create_user(legacy_id, original_config, auth_id=legacy_id)

    response = client.post("/db/join", json=join_payload(account_id, "Replacement profile"))
    assert response.status_code == 200, response.text
    assert response.json()["user"]["user_id"] == legacy_id
    assert response.json()["user"]["config"] == original_config
    assert client.post("/db/login", json={"auth_id": account_id}).json()["user"] == response.json()["user"]

    mismatch = client.post("/db/join", json=join_payload(account_id + 1, "Wrong account"))
    assert mismatch.status_code == 403
