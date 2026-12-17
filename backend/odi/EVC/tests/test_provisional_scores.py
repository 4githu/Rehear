import asyncio
from uuid import uuid4

import pytest
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient

from odi.EVC.pipeline import create_pipeline_session
from odi.EVC.report_v2 import report_service as service
from odi.EVC.report_v2.report_aggregation import aggregate_report
from odi.EVC.report_v2.report_schema import ReportFinishRequest
from odi.EVC.schema import SmartStartOptions
from odi.EVC.session_store import session_store
from odi.EVC.router import router
from odi.EVC.tests.test_report_generation import segment
from odi.EVC.tests.test_report_followup import init_test_db
from odi.db import odidb


def test_provisional_poll_concurrency_ownership_and_failure(monkeypatch):
    async def scenario():
        started = await create_pipeline_session(SmartStartOptions(presentation_title="scores", seed=7), store=session_store)
        record = await session_store.get_authorized_session(started.session_id, started.session_token)
        a, b = segment(1, -.7, 3), segment(2, .9, 8)
        a.speech_metrics.word_count = 1
        b.speech_metrics.word_count = 20
        record.report_segments.extend([a, b])
        record.step = 2
        expected = aggregate_report(segments=[a, b])
        entered, release = asyncio.Event(), asyncio.Event()

        async def wait_provider(*args, **kwargs):
            entered.set()
            await release.wait()
            raise service.ReportInsightProviderError("unavailable")

        generate = service._generate_from_snapshot

        async def interrupt_after_generation(*args, **kwargs):
            await generate(*args, **kwargs)
            raise RuntimeError("interrupted before response")

        monkeypatch.setattr(service, "generate_report_insight", wait_provider)
        monkeypatch.setattr(service, "_generate_from_snapshot", interrupt_after_generation)
        payload = ReportFinishRequest(request_id=uuid4())
        task = asyncio.create_task(service.finish_session_with_report(session_id=started.session_id, token=started.session_token, payload=payload, provider=object()))
        await entered.wait()
        app = FastAPI()
        app.include_router(router, prefix="/odi")
        path = f"/odi/xreal_rehear/evc/sessions/{started.session_id}"
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            headers = {"X-EVC-Session-Token": started.session_token}
            response = await client.get(path + "/report", headers=headers)
            assert response.status_code == 200
            data = response.json()
            assert data["status"] == "generating" and data["report"] is None
            assert data["provisional_scores"] == {"source_segment_count": 2, "overall_score": expected.score.overall_score, **expected.score_card.scores.model_dump()}
            denied = await client.get(path + "/report", headers={"X-EVC-Session-Token": "wrong"})
            assert denied.status_code in (401, 403, 404)
            conflict = await client.post(path + "/finish", headers=headers, json={"request_id": str(uuid4())})
            assert conflict.status_code == 409
            release.set()
            with pytest.raises(RuntimeError):
                await task
            failed = (await client.get(path + "/report", headers=headers)).json()
            assert failed["status"] == "failed" and failed["report"] is None
            assert failed["provisional_scores"] == data["provisional_scores"]
        await session_store.delete_session(started.session_id, started.session_token)
    asyncio.run(scenario())


@pytest.mark.parametrize("steps,accepted", [([1], 2), ([1, 3], 3), ([1, 1], 2)])
def test_incomplete_snapshot_never_exposes_provisional_scores(monkeypatch, steps, accepted):
    async def scenario():
        started = await create_pipeline_session(SmartStartOptions(presentation_title="synthetic", seed=7), store=session_store)
        record = await session_store.get_authorized_session(started.session_id, started.session_token)
        record.step = accepted
        record.report_segments = [segment(step, .2, step) for step in steps]
        monkeypatch.delenv("OPENAI_API_KEY", raising=False)
        with pytest.raises(service.ReportSourceMissingError, match="incomplete"):
            await service.finish_session_with_report(session_id=started.session_id, token=started.session_token,
                payload=ReportFinishRequest(request_id=uuid4()), store=session_store)
        status = await service.get_session_report_status(session_id=started.session_id, token=started.session_token, store=session_store)
        assert status.provisional_scores is None and status.report is None
        await session_store.delete_session(started.session_id, started.session_token)
    asyncio.run(scenario())


def test_owned_segment_read_rejects_mixed_owners(tmp_path):
    path = tmp_path / "test.db"
    init_test_db(path)
    odidb.upsert_presentation_segment(evc_session_id="evc", step=1, owner_user_id="owner", pre_session_pin="1234", segment=segment(1, .2, 1).model_dump(mode="json"), db_path=path)
    assert len(odidb.list_owned_presentation_segments("evc", "owner", "1234", db_path=path)) == 1
    odidb.upsert_presentation_segment(evc_session_id="evc", step=2, owner_user_id="other", pre_session_pin="1234", segment=segment(2, .8, 2).model_dump(mode="json"), db_path=path)
    with pytest.raises(ValueError):
        odidb.list_owned_presentation_segments("evc", "owner", "1234", db_path=path)


def test_web_pre_session_provisional_scores_require_owner(monkeypatch):
    from odi.db import router as db_router
    from starlette.requests import Request

    request = Request({"type": "http", "headers": []})

    monkeypatch.setattr(db_router, "get_user_id_from_jwt", lambda request: "owner")
    monkeypatch.setattr(db_router, "require_pre_session_owner", lambda pin, user: {"state": "running", "report_status": "generating"})
    monkeypatch.setattr(odidb, "get_report_job_by_pre_session_pin", lambda pin: {"evc_session_id": "evc"})
    row = segment(1, .2, 1).model_dump(mode="json")
    monkeypatch.setattr(odidb, "list_owned_presentation_segments", lambda evc, user, pin: [row])
    monkeypatch.setattr(odidb, "get_explicit_evc_binding", lambda pin: None)
    data = asyncio.run(db_router.get_pre_session("1234", request))["pre_session"]
    assert data["provisional_scores"] is None  # owned rows alone cannot prove completeness
    monkeypatch.setattr(odidb, "list_owned_presentation_segments", lambda *args: [])
    assert asyncio.run(db_router.get_pre_session("1234", request))["pre_session"]["provisional_scores"] is None
    def reject(*args):
        raise ValueError("owner mismatch")
    monkeypatch.setattr(odidb, "list_owned_presentation_segments", reject)
    assert asyncio.run(db_router.get_pre_session("1234", request))["pre_session"]["provisional_scores"] is None
    monkeypatch.setattr(db_router, "require_pre_session_owner", reject)
    with pytest.raises(ValueError):
        asyncio.run(db_router.get_pre_session("1234", request))
