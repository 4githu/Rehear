import asyncio
import json
from pathlib import Path
from uuid import uuid4

import pytest

from odi.db import odidb
from odi.EVC import report_service
from odi.EVC.report_schema import ReportFinishRequest, ReportSegmentRecord
from odi.EVC.schema import SmartStartOptions
from odi.EVC.session_store import SessionStore
from odi.EVC.tests.test_report_integrity import bind_db


@pytest.fixture
def recorded_segments():
    directory = Path(__file__).resolve().parents[3] / ".pytest_cache" / "rehear-wav-baseline"
    capture = next(directory.glob("A00*.snapshot.json"), None)
    if capture is None:
        pytest.skip("The private WAV snapshot is unavailable")
    wav = json.loads(capture.read_text(encoding="utf-8"))
    return wav["title"], [ReportSegmentRecord.model_validate(row) for row in wav["segments"]]


async def _start_report(path, pin, template, recorded_segments):
    store = SessionStore()
    title, segments = recorded_segments
    record, token = await store.create_session(
        SmartStartOptions(presentation_title=title, seed=1), owner_user_id="owner",
        pre_session_pin=pin, template_id=template,
    )
    record.report_segments = segments
    record.step = len(segments)
    odidb.bind_pre_session_evc(pin, str(record.session_id), db_path=path)
    for segment in segments:
        odidb.upsert_presentation_segment(
            evc_session_id=str(record.session_id), step=segment.step, owner_user_id="owner",
            pre_session_pin=pin, segment=segment.model_dump(mode="json"),
        )
    return store, record, token


@pytest.mark.parametrize("compatible_provider_setup", [True, False])
def test_interrupted_generated_report_resumes_frozen_policy_and_input(
    monkeypatch, tmp_path, recorded_segments, compatible_provider_setup,
):
    path = tmp_path / "interrupted.db"
    template, pin = bind_db(monkeypatch, path)
    monkeypatch.setenv("EVC_REPORT_POLICY_MODE", "active")
    monkeypatch.setattr(report_service, "provider_setting", lambda _: None)
    policy_calls = []

    async def record_candidate(**kwargs):
        policy_calls.append(kwargs)
        return None

    monkeypatch.setattr(report_service, "generate_policy_report", record_candidate)
    commit = odidb.finish_linked_pre_session

    def stop_before_commit(**kwargs):
        raise asyncio.CancelledError()

    async def run():
        store, record, token = await _start_report(path, pin, template, recorded_segments)
        session = dict(session_id=record.session_id, token=token, store=store)
        monkeypatch.setattr(odidb, "finish_linked_pre_session", stop_before_commit)
        with pytest.raises(asyncio.CancelledError):
            await report_service.finish_session_with_report(
                **session, payload=ReportFinishRequest(request_id=uuid4(), planned_seconds=180),
            )
        assert (await report_service.get_session_report_status(**session)).status == "failed"
        assert odidb.get_pre_session_by_pin(pin)["session_id"] is None
        with odidb.get_conn(path) as connection:
            connection.execute("DELETE FROM presentation_segments WHERE evc_session_id = ?", (str(record.session_id),))
        monkeypatch.setattr(odidb, "finish_linked_pre_session", commit)
        monkeypatch.setenv("EVC_REPORT_POLICY_MODE", "legacy")
        if not compatible_provider_setup:
            monkeypatch.setattr(report_service, "OPENAI_EVC_MODEL", "changed-provider-setup")
        result = await report_service.recover_pre_session_report(
            pin_code=pin, owner_user_id="owner", request_id=uuid4(), planned_seconds=600,
        )
        if compatible_provider_setup:
            assert policy_calls[0] == policy_calls[1]
            assert policy_calls[1]["mode"] == "active"
            assert policy_calls[1]["segments"] == recorded_segments[1]
        else:
            assert len(policy_calls) == 1
            assert "ai_insight_fallback" in result.report.generation.warnings
        assert result.report.duration.planned_seconds == 180
        assert (await report_service.get_session_report_status(**session)).report == result.report

    asyncio.run(run())


def test_reply_lost_after_commit_returns_database_report_and_cleans_context(monkeypatch, tmp_path, recorded_segments):
    path = tmp_path / "lost-reply.db"
    template, pin = bind_db(monkeypatch, path)
    monkeypatch.setenv("EVC_REPORT_POLICY_MODE", "legacy")
    monkeypatch.setattr(report_service, "provider_setting", lambda _: None)
    commit = odidb.finish_linked_pre_session

    def commit_then_lose_reply(**kwargs):
        commit(**kwargs)
        raise ConnectionError("reply interrupted after commit")

    async def run():
        store, record, token = await _start_report(path, pin, template, recorded_segments)
        session = dict(session_id=record.session_id, token=token, store=store)
        payload = ReportFinishRequest(request_id=uuid4())
        monkeypatch.setattr(odidb, "finish_linked_pre_session", commit_then_lose_reply)
        with pytest.raises(ConnectionError):
            await report_service.finish_session_with_report(**session, payload=payload)
        status = await report_service.get_session_report_status(**session)
        assert status.status == "ready" and status.error is None
        result = await report_service.finish_session_with_report(**session, payload=payload)
        assert result.report == status.report
        with odidb.get_conn(path) as connection:
            assert connection.execute("SELECT count(*) FROM sessions WHERE state = 'completed'").fetchone()[0] == 1
            context = connection.execute("SELECT snapshot_json, lease_token FROM presentation_report_contexts").fetchone()
            assert tuple(context) == (None, None)
        odidb.delete_session(result.persistent_session_id, user_id="owner", db_path=path)
        with odidb.get_conn(path) as connection:
            assert connection.execute("SELECT count(*) FROM presentation_report_contexts").fetchone()[0] == 0

    asyncio.run(run())


def test_lease_expiry_fences_old_publish_failure_and_unfenced_writers(monkeypatch, tmp_path):
    path = tmp_path / "fence.db"
    template, pin = bind_db(monkeypatch, path)
    evc_id = str(uuid4())
    odidb.bind_pre_session_evc(pin, evc_id, db_path=path)
    identity = dict(pin_code=pin, evc_session_id=evc_id, owner_user_id="owner", template_id=template)
    with pytest.raises(PermissionError):
        odidb.claim_report_context(**{**identity, "owner_user_id": "other"}, request_id="foreign", lease_seconds=120)
    first = odidb.claim_report_context(**identity, request_id="first", lease_seconds=120, snapshot={"version": 1})
    for request_id in ("first", "another"):
        with pytest.raises(odidb.ReportLeaseError):
            odidb.claim_report_context(**identity, request_id=request_id, lease_seconds=120)
    with pytest.raises(odidb.ReportLeaseError):
        odidb.finish_linked_pre_session(pin_code=pin, user_id="owner", template_id=template, feedback={})

    with odidb.get_conn(path) as connection:
        connection.execute("UPDATE presentation_report_contexts SET lease_until = '2020-01-01T00:00:00Z'")
    assert odidb.recover_stale_report_jobs(db_path=path) == 1
    second = odidb.claim_report_context(**identity, request_id="second", lease_seconds=120, snapshot={"version": 2})
    assert second["snapshot"] == first["snapshot"] == {"version": 1}
    assert second["request_id"] == first["request_id"]
    assert not odidb.fail_report_context(evc_session_id=evc_id, lease_token=first["lease_token"], error_code="stale")
    finish = dict(pin_code=pin, user_id="owner", template_id=template, evc_session_id=evc_id,
                  report_request_id=second["request_id"])
    with pytest.raises(odidb.ReportLeaseError):
        odidb.finish_linked_pre_session(**finish, report_lease_token=first["lease_token"], feedback={})
    feedback = {"version": "presentation-report-v2", "marker": "winner"}
    saved = odidb.finish_linked_pre_session(**finish, report_lease_token=second["lease_token"], feedback=feedback)
    assert odidb.finish_linked_pre_session(**finish, report_lease_token=first["lease_token"], feedback={}) == saved
    assert not odidb.fail_report_context(evc_session_id=evc_id, lease_token=first["lease_token"], error_code="stale")
    assert odidb.get_linked_report_state(**identity) == {"status": "ready", "odi_session_id": saved, "feedback": feedback}


def test_expired_snapshot_is_scrubbed_without_reopening_report(monkeypatch, tmp_path):
    path = tmp_path / "expired.db"
    template, pin = bind_db(monkeypatch, path)
    evc_id = str(uuid4())
    odidb.bind_pre_session_evc(pin, evc_id, db_path=path)
    identity = dict(pin_code=pin, evc_session_id=evc_id, owner_user_id="owner", template_id=template)
    odidb.claim_report_context(**identity, request_id="first", lease_seconds=120, snapshot={"version": 1})
    with odidb.get_conn(path) as connection:
        connection.execute("UPDATE presentation_report_contexts SET lease_until = '2020-01-01T00:00:00Z',"
                           " expires_at = '2020-01-01T00:00:00Z'")
    odidb.recover_stale_report_jobs(db_path=path)
    assert odidb.get_linked_report_state(**identity) == {"status": "failed", "error_code": "snapshot_expired"}
    with odidb.get_conn(path) as connection:
        assert connection.execute("SELECT snapshot_json FROM presentation_report_contexts").fetchone()[0] is None
    with pytest.raises(odidb.ReportSnapshotUnavailableError):
        odidb.claim_report_context(**identity, request_id="second", lease_seconds=120, snapshot={"version": 2})


def test_completed_report_reassessment_expired_lease_cannot_overwrite(monkeypatch, tmp_path):
    path = tmp_path / "retry-fence.db"
    template, pin = bind_db(monkeypatch, path)
    evc_id = str(uuid4())
    odidb.bind_pre_session_evc(pin, evc_id, db_path=path)
    identity = dict(pin_code=pin, evc_session_id=evc_id, owner_user_id="owner", template_id=template)
    claim = odidb.claim_report_context(**identity, request_id="original", lease_seconds=120, snapshot={"version": 1})
    feedback = {"version": "presentation-report-v2", "generation": {"generator": "deterministic-v2"}, "marker": "original"}
    saved = odidb.finish_linked_pre_session(pin_code=pin,user_id="owner",template_id=template,
        evc_session_id=evc_id,report_request_id=claim["request_id"],report_lease_token=claim["lease_token"],feedback=feedback)
    first = odidb.claim_report_reassessment(**identity, request_id="retry1", lease_seconds=120)
    with odidb.get_conn(path) as connection:
        connection.execute("UPDATE presentation_report_reassessment_requests SET lease_until='2020-01-01T00:00:00Z'")
    assert odidb.get_linked_report_state(**identity)["feedback"]["evaluation"]["status"] == "partial"
    second = odidb.claim_report_reassessment(**identity, request_id="retry2", lease_seconds=120)
    with pytest.raises(odidb.ReportLeaseError):
        odidb.finish_report_reassessment(**identity, request_id="retry1", lease_token=first["lease_token"], feedback={"marker": "stale"})
    result = odidb.finish_report_reassessment(**identity, request_id="retry2", lease_token=second["lease_token"],
        feedback={"generation": {"generator": "deterministic-v2+openai-insight"}, "marker": "winner"})
    assert result["odi_session_id"] == saved
    assert result["feedback"]["marker"] == "winner"
    assert result["feedback"]["evaluation"]["status"] == "complete"
    assert odidb.claim_report_reassessment(**identity, request_id="retry1", lease_seconds=120) == result
