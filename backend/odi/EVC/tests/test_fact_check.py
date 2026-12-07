import asyncio
from datetime import date
from uuid import uuid4

from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient
import pytest

from odi.EVC.report_v2.fact_check import (
    FactSource, FactSourceDraft, OfficialSourcePages, OpenAIFactSearch, _official_url,
)
from odi.EVC.router import router
from odi.EVC.schema import SmartStartOptions
from odi.EVC.session_store import session_store
from odi.EVC.tests.test_report_generation import segment

CLAIM = "Apollo 11 landed on the Moon in 1969."
EXCERPT = "Apollo 11 landed on the Moon in July 1969."


@pytest.mark.parametrize("mode, expected", [
    ("supports", "supported"),
    ("refutes", "refuted"),
    ("conflicting", "conflicting"),
    ("unverified", "insufficient_evidence"),
    ("failure", "unavailable"),
])
def test_fact_check_is_consensual_and_preserves_ready_report(monkeypatch, mode, expected):
    calls = []

    async def search(_, quote):
        calls.append(quote)
        if mode == "failure":
            raise TimeoutError
        cited = FactSourceDraft(url="https://www.nasa.gov/mission/apollo-11/", title="NASA",
                               excerpt=EXCERPT, stance="refutes" if mode == "refutes" else "supports")
        if mode == "conflicting":
            return (cited, cited.model_copy(update={"url": "https://history.nasa.gov/apollo.html", "stance": "refutes"}))
        return (cited,)

    async def confirm(_, draft):
        if mode == "unverified":
            return None
        return FactSource(**draft.model_dump(), retrieved_on=date(2026, 12, 3))

    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    monkeypatch.setattr(OpenAIFactSearch, "search", search)
    monkeypatch.setattr(OfficialSourcePages, "confirm", confirm)

    async def run():
        record, token = await session_store.create_session(SmartStartOptions(presentation_title="합성 발표"))
        evidence = segment(1, .7, 5)
        evidence.transcript = CLAIM
        record.report_segments = [evidence]
        record.step = evidence.step
        root = f"/xreal_rehear/evc/sessions/{record.session_id}"
        app = FastAPI()
        app.include_router(router)
        headers = {"X-EVC-Session-Token": token}
        try:
            async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as http:
                route = root + "/report/fact-check"
                assert (await http.get(route, headers=headers)).status_code == 404
                assert (await http.get(route)).status_code == 401
                finish = await http.post(root + "/finish", headers=headers, json={"request_id": str(uuid4())})
                assert finish.status_code == 200 and calls == []
                ready = (await http.get(root + "/report", headers=headers)).json()
                selected, = (await http.get(route, headers=headers)).json()
                assert selected["quote"] == CLAIM and selected["end_sec"] == 5.0
                payload = {"evidence_id": selected["evidence_id"], "quote": CLAIM, "public_claim_consent": True}
                unchecked = await http.post(route, headers=headers, json={**payload, "public_claim_consent": 1})
                wrong_quote = await http.post(route, headers=headers, json={**payload, "quote": "An invented 1968 quote."})
                assert unchecked.status_code == wrong_quote.status_code == 422 and calls == []
                checked = await http.post(route, headers=headers, json=payload)
                assert checked.status_code == 200
                result = checked.json()
                assert result["status"] == expected and calls == [CLAIM]
                if result["sources"]:
                    assert result["sources"][0]["retrieved_on"] == "2026-12-03"
                    assert result["sources"][0]["excerpt"] == EXCERPT
                assert (await http.get(root + "/report", headers=headers)).json() == ready
        finally:
            await session_store.delete_session(record.session_id, token)

    asyncio.run(run())


@pytest.mark.parametrize("url", (
    "https://nasa.gov.example.com/x", "https://nasa.gov@evil.example/x", "http://nasa.gov/x",
    "https://nasa.gov:8080/x", "https://127.0.0.1/x",
))
def test_retrieval_accepts_only_official_https_origins(url):
    assert _official_url(url) is None


def test_official_http_body_must_contain_excerpt_without_following_redirects(monkeypatch):
    import httpx

    transport = httpx.MockTransport(lambda request: {
        "/confirmed": httpx.Response(200, headers={"content-type": "text/html"}, text=(
            '<meta property="article:published_time" content="1969-07-20T00:00:00Z">'
            '<script>Hidden reference not in article.</script>'
            '<article><p>Apollo 11 landed on the <strong>Moon</strong> in July 1969.</p></article>'
        )),
        "/redirect": httpx.Response(302, headers={"location": "https://example.org/untrusted"}),
    }[request.url.path])
    original = httpx.AsyncClient
    monkeypatch.setattr(httpx, "AsyncClient", lambda **options: original(transport=transport, **options))

    async def run():
        official = OfficialSourcePages()
        draft = FactSourceDraft(url="https://nasa.gov/confirmed", title="NASA", excerpt=EXCERPT, stance="supports")
        source = await official.confirm(draft)
        assert source is not None and source.published_on == date(1969, 7, 20)
        assert await official.confirm(draft.model_copy(update={"excerpt": "Hidden reference not in article."})) is None
        assert await official.confirm(draft.model_copy(update={"url": "https://nasa.gov/redirect"})) is None

    asyncio.run(run())
