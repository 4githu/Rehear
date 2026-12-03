import asyncio
from pathlib import Path

import pytest
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient

from odi.db import odidb
from odi.EVC import pipeline
from odi.EVC import router as evc_router
from odi.EVC.schema import SmartStartOptions
from odi.EVC.session_store import SessionStore


def test_bind_failure_cleans_session_and_slide_and_allows_retry(tmp_path, monkeypatch):
    db = tmp_path / 'isolated.db'
    original_get_conn = odidb.get_conn
    # Guard all implicit and nested DB calls, including default arguments.
    def isolated_conn(db_path=db):
        assert Path(db_path) == db, f'unexpected database: {db_path}'
        return original_get_conn(db)
    monkeypatch.setattr(odidb, 'get_conn', isolated_conn)
    for name in ('get_pre_session_by_pin', 'get_template', 'get_user', 'claim_pre_session',
                 'release_pre_session_claim', 'bind_pre_session_evc', 'get_report_job_by_pre_session_pin'):
        original = getattr(odidb, name)
        monkeypatch.setattr(odidb, name, lambda *a, _fn=original, **kw: _fn(*a, **{**kw, 'db_path': db}))
    odidb.init_db(schema_path=Path(odidb.__file__).with_name('schema.sql'), db_path=db)
    odidb.create_user('owner', {}, db_path=db)
    template = odidb.create_template('owner', {}, db_path=db)
    pin = odidb.create_pre_session(template, db_path=db)['pin_code']
    monkeypatch.setattr(evc_router, 'validate_provider_configuration', lambda _: None)
    store = SessionStore(max_sessions=1)
    monkeypatch.setattr(evc_router, 'session_store', store)
    original_create = pipeline.create_pipeline_session
    async def create(*args, **kwargs):
        return await original_create(*args, **kwargs, store=store)
    monkeypatch.setattr(evc_router, 'create_pipeline_session', create)
    uploaded = []
    async def save(upload, directory):
        path = tmp_path / f'slide-{len(uploaded)}.pdf'
        path.write_bytes(b'test slide')
        uploaded.append(path)
        return path
    monkeypatch.setattr(evc_router, 'save_slide_upload', save)
    monkeypatch.setattr(evc_router, 'extract_slides', lambda _: [])
    bind = odidb.bind_pre_session_evc
    def fail_bind(*args):
        raise RuntimeError('injected bind failure')
    monkeypatch.setattr(odidb, 'bind_pre_session_evc', fail_bind)

    async def scenario():
        app = FastAPI()
        app.include_router(evc_router.router)
        async with AsyncClient(transport=ASGITransport(app=app), base_url='http://test') as client:
            async def start():
                return await client.post('/xreal_rehear/evc/smart-start', data={'presentation_title': 'test', 'pre_session_pin': pin}, files={'slide_file': ('slide.pdf', b'pdf', 'application/pdf')})
            failed = await start()
            assert failed.status_code == 500
            assert await store.active_count() == 0
            assert not uploaded[0].exists()
            assert odidb.get_pre_session_by_pin(pin)['state'] == 'waiting'
            monkeypatch.setattr(odidb, 'bind_pre_session_evc', bind)
            retry = await start()
            assert retry.status_code == 200, retry.text
            assert await store.active_count() == 1
            with isolated_conn() as conn:
                row = conn.execute('SELECT state, evc_session_id FROM pre_sessions WHERE pin_code = ?', (pin,)).fetchone()
                assert row['state'] == 'running'
                assert row['evc_session_id'] == retry.json()['session_id']
            from uuid import UUID
            await store.delete_session(UUID(retry.json()['session_id']), retry.json()['session_token'])
            assert not uploaded[1].exists()
    asyncio.run(scenario())


def test_pipeline_response_failure_discards_created_session(tmp_path, monkeypatch):
    store = SessionStore(max_sessions=1)
    slide = tmp_path / 'slide.pdf'
    slide.write_bytes(b'test')
    def fail(*args, **kwargs):
        raise RuntimeError('injected response failure')
    monkeypatch.setattr(pipeline, 'aggregate_state', fail)
    async def scenario():
        with pytest.raises(RuntimeError, match='injected'):
            await pipeline.create_pipeline_session(SmartStartOptions(presentation_title='test'), slide_file_path=str(slide), store=store)
        assert await store.active_count() == 0
        assert not slide.exists()
    asyncio.run(scenario())
