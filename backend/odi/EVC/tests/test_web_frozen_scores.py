import asyncio
from uuid import uuid4

from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient

from auth import JMT
from odi.db import odidb, router as db_router
from odi.EVC.pipeline import create_pipeline_session
from odi.EVC.report_v2 import report_service
from odi.EVC.report_v2.report_schema import ProvisionalScores, ReportFinishRequest
from odi.EVC.schema import SmartStartOptions
from odi.EVC.session_store import SessionStore
from odi.EVC.tests.test_report_followup import create_linked_pre_session, init_test_db
from odi.EVC.tests.test_report_generation import segment


def test_web_frozen_scores_integration(monkeypatch, tmp_path):
    path = tmp_path / 'isolated.db'
    init_test_db(path)
    template, pin = create_linked_pre_session(path)
    odidb.claim_pre_session(pin, db_path=path)
    names = ['get_pre_session_by_pin', 'get_template', 'get_explicit_evc_binding',
             'list_owned_presentation_segments', 'claim_report_context', 'get_linked_report_state',
             'finish_linked_pre_session', 'fail_report_context']
    for name in names:
        original = getattr(odidb, name)
        def bound(*args, _fn=original, **kwargs):
            return _fn(*args, **{**kwargs, 'db_path': path})
        monkeypatch.setattr(odidb, name, bound)
    monkeypatch.setattr(JMT, 'SECRET_KEY', 'isolated-test-secret')
    monkeypatch.setattr(JMT, 'ALGORITHM', 'HS256')
    owner = db_router.make_user_token({'user_id': 'owner'})
    other = db_router.make_user_token({'user_id': 'other'})

    async def run():
        store = SessionStore()
        monkeypatch.setattr(db_router, 'session_store', store)
        started = await create_pipeline_session(SmartStartOptions(presentation_title='test', seed=7),
            owner_user_id='owner', template_id=template, pre_session_pin=pin, store=store)
        record = await store.get_authorized_session(started.session_id, started.session_token)
        record.step = 1
        record.report_segments = [segment(1, .2, 1)]
        odidb.upsert_presentation_segment(evc_session_id=str(record.session_id), step=1,
            owner_user_id='owner', pre_session_pin=pin,
            segment=record.report_segments[0].model_dump(mode='json'), db_path=path)
        odidb.bind_pre_session_evc(pin, str(record.session_id), db_path=path)
        entered, release = asyncio.Event(), asyncio.Event()
        async def provider(*args, **kwargs):
            entered.set()
            await release.wait()
            raise report_service.ReportInsightProviderError('unavailable')
        monkeypatch.setattr(report_service, 'generate_report_insight', provider)
        task = asyncio.create_task(report_service.finish_session_with_report(session_id=record.session_id,
            token=started.session_token, payload=ReportFinishRequest(request_id=uuid4()),
            provider=object(), store=store))
        await asyncio.wait_for(entered.wait(), 5)
        app = FastAPI()
        app.include_router(db_router.router, prefix='/odi')
        async with AsyncClient(transport=ASGITransport(app=app), base_url='http://test') as client:
            async def get(token=owner):
                return await client.get(f'/odi/db/pre-sessions/{pin}', cookies={'odi_token': token})
            assert (await get(other)).status_code == 403
            assert (await client.get(f'/odi/db/pre-sessions/{pin}')).status_code == 401
            response = await get()
            assert response.status_code == 200
            expected = record.provisional_scores.model_dump(mode='json')
            assert response.json()['pre_session']['provisional_scores'] == expected
            assert started.session_token not in response.text
            async with record.lock:
                assert (await asyncio.wait_for(get(), 2)).json()['pre_session']['provisional_scores'] is None
            async with store._store_lock:
                assert (await asyncio.wait_for(get(), 2)).json()['pre_session']['provisional_scores'] is None
            record.owner_user_id = 'other'
            assert (await get()).json()['pre_session']['provisional_scores'] is None
            record.owner_user_id = 'owner'
            record.pre_session_pin = 'wrong'
            assert (await get()).json()['pre_session']['provisional_scores'] is None
            record.pre_session_pin = pin
            monkeypatch.setattr(db_router, 'session_store', SessionStore())
            assert (await get()).json()['pre_session']['provisional_scores'] is None
            monkeypatch.setattr(db_router, 'session_store', store)
            with odidb.get_conn(path) as conn:
                conn.execute('UPDATE pre_sessions SET evc_session_id = NULL WHERE pin_code = ?', (pin,))
            assert (await get()).json()['pre_session']['provisional_scores'] is None
            with odidb.get_conn(path) as conn:
                conn.execute('UPDATE pre_sessions SET evc_session_id = ? WHERE pin_code = ?', (str(record.session_id), pin))
            release.set()
            result = await asyncio.wait_for(task, 5)
            assert result.report.score.overall_score == expected['overall_score']
            assert (await get()).json()['pre_session']['provisional_scores'] is None
            assert odidb.get_pre_session_by_pin(pin)['session_id'] == result.persistent_session_id
            await store.delete_session(record.session_id, started.session_token)
    asyncio.run(run())


def test_frozen_snapshot_expiry_and_delete():
    async def run():
        clock = [0.0]
        store = SessionStore(ttl_s=10, monotonic_clock=lambda: clock[0])
        record, token = await store.create_session(SmartStartOptions(presentation_title='test', seed=1),
            owner_user_id='owner', pre_session_pin='1234')
        record.report_generation_status = 'generating'
        record.provisional_scores = ProvisionalScores(source_segment_count=1, overall_score=50,
            engagement=50, clarity=50, credibility=50)
        assert await store.frozen_scores_for_binding(uuid4(), 'owner', '1234') is None
        assert await store.frozen_scores_for_binding(record.session_id, 'owner', '1234') is not None
        clock[0] = 11
        assert await store.frozen_scores_for_binding(record.session_id, 'owner', '1234') is None
        clock[0] = 0
        await store.delete_session(record.session_id, token)
        assert await store.frozen_scores_for_binding(record.session_id, 'owner', '1234') is None
    asyncio.run(run())
