from pathlib import Path

import fitz
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from odi.files import router as routes, service


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(service, "BASE_DIR", tmp_path)
    monkeypatch.setattr(service, "STORAGE_ROOT", tmp_path / "storage" / "odi")
    actor = {"user_id": "owner"}
    monkeypatch.setattr(routes, "get_user_id_from_jwt", lambda _: actor["user_id"])
    app = FastAPI()
    app.include_router(routes.router)
    return TestClient(app), actor


def test_pdf_rejects_corrupt_content_and_accepts_actual_pages(client):
    web, _ = client
    invalid = web.post("/files/upload-temp", data={"role": "slide"}, files={"file": ("broken.pdf", b"not a PDF", "application/pdf")})
    assert invalid.status_code == 422
    assert not list(Path(service.STORAGE_ROOT).rglob("*.pdf"))

    with fitz.open() as pdf:
        pdf.new_page()
        pdf.new_page()
        content = pdf.tobytes()
    uploaded = web.post("/files/upload-temp", data={"role": "slide"}, files={"file": ("slides.pdf", content, "application/pdf")})
    assert uploaded.status_code == 200
    assert uploaded.json()["file"]["page_count"] == 2


def test_file_read_is_owner_scoped_and_missing_file_is_not_found(client):
    web, actor = client
    payload = b"synthetic owner script"
    uploaded = web.post("/files/upload-temp", data={"role": "script"}, files={"file": ("script.txt", payload, "text/plain")})
    assert uploaded.status_code == 200
    path = uploaded.json()["file"]["storage_path"]
    assert web.get("/files/read", params={"path": path}).content == payload
    actor["user_id"] = "other"
    assert web.get("/files/read", params={"path": path}).status_code == 404
    actor["user_id"] = "owner"
    service.path_from_storage_path(path).unlink()
    assert web.get("/files/read", params={"path": path}).status_code == 404
