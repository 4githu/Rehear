"""Unit and live PostgreSQL integration tests for odidb PostgreSQL adapter."""
from __future__ import annotations

import os
import pytest
from fastapi.testclient import TestClient

from odi.db import odidb
from odi.db.pg_adapter import translate_qmark_sql

PG_DSN = os.environ.get("REHEAR_TEST_PG_DSN", "")


def test_translate_qmark_sql_preserves_literals_and_escapes_percent():
    sql = "SELECT * FROM t WHERE a=? AND b LIKE '%foo?bar%' AND c=?"
    assert translate_qmark_sql(sql) == "SELECT * FROM t WHERE a=%s AND b LIKE '%foo?bar%' AND c=%s"
    assert translate_qmark_sql("BEGIN IMMEDIATE") == ""
    assert translate_qmark_sql("INSERT OR IGNORE INTO x VALUES (?, ?)") == "INSERT INTO x VALUES (%s, %s) ON CONFLICT DO NOTHING"


@pytest.mark.skipif(not PG_DSN, reason="REHEAR_TEST_PG_DSN not set")
def test_practice_lists_missions_by_effective_start(monkeypatch):
    from fastapi import FastAPI
    from odi.coaching import router as coaching

    monkeypatch.setenv("REHEAR_DATABASE_URL", PG_DSN)
    odidb.ensure_report_schema()
    user_id = odidb.make_id("pg_practice")
    monkeypatch.setattr(coaching, "get_user_id_from_jwt", lambda request: user_id)
    app = FastAPI()
    app.include_router(coaching.router, prefix="/odi")
    odidb.create_user(user_id, {})
    try:
        feedback = {"recommended_trainings": [{"id": "training-speech_rate"}]}
        generated = "2026-01-01T23:30:00Z"
        ended = "2026-01-02T07:00:00+09:00"
        report = {**feedback, "generation": {"generated_at": generated}}
        with odidb.get_conn() as conn:
            conn.executemany(
                """INSERT INTO sessions (session_id, user_id, template, state, feedback, ended_at)
                   VALUES (?, ?, '{}', 'completed', ?, ?)""",
                [
                    (user_id + "_a", user_id, odidb.json_dumps(report), None),
                    (user_id + "_b", user_id, odidb.json_dumps(feedback), ended),
                ],
            )
        with TestClient(app) as client:
            response = client.get("/odi/coaching/practice")
        assert response.status_code == 200
        missions = response.json()["missions"]
        assert [item["created_at"] for item in missions["current"]] == [generated]
        assert [item["created_at"] for item in missions["history"]] == [ended]
    finally:
        with odidb.get_conn() as conn:
            conn.execute("DELETE FROM users WHERE user_id = ?", (user_id,))


@pytest.mark.skipif(not PG_DSN, reason="REHEAR_TEST_PG_DSN not set")
def test_odidb_full_lifecycle_against_live_postgres(monkeypatch):
    monkeypatch.setenv("REHEAR_DATABASE_URL", PG_DSN)
    odidb._REPORT_SCHEMA_READY.clear()
    odidb.init_db()

    auth_id = "pg_test_chobab_user_001"
    user_id = "usr_pg_test_001"
    evc_id = "evc_pg_test_001"
    with odidb.get_conn() as conn:
        conn.execute("DELETE FROM presentation_segments WHERE evc_session_id = ?", (evc_id,))
        conn.execute("DELETE FROM users WHERE auth_id = ? OR user_id = ?", (auth_id, user_id))

    try:
        # 1. User creation mapped to chobab auth_id
        odidb.create_user(user_id=user_id, config={"locale": "ko"}, auth_id=auth_id)
        fetched_user = odidb.get_user_by_auth_id(auth_id)
        assert fetched_user is not None
        assert fetched_user["user_id"] == user_id

        # 2. Template creation & listing
        tmpl_id = "tmpl_pg_test_001"
        tmpl_payload = {
            "type": "presentation",
            "owner_id": user_id,
            "environment": {"title": "PG 테스트 발표", "audience_count": 5},
        }
        odidb.create_template(template_id=tmpl_id, owner_id=user_id, template=tmpl_payload)
        fetched_tmpl = odidb.get_template(tmpl_id)
        assert fetched_tmpl is not None
        assert fetched_tmpl["template"]["environment"]["title"] == "PG 테스트 발표"

        # 3. Pre-session PIN creation & lookup (exercises julianday + json_extract)
        created_pin = odidb.create_pre_session(template_id=tmpl_id)
        pin_code = created_pin["pin_code"]
        fetched_pin = odidb.get_pre_session_by_pin(pin_code)
        assert fetched_pin is not None
        assert fetched_pin["state"] == "waiting"

        # 4. Session completion + XP trigger verification
        session_id = odidb.create_session_with_snapshot(
            user_id=user_id,
            template=tmpl_payload,
            template_id=tmpl_id,
            state="running",
        )
        feedback_payload = {
            "version": "v2",
            "evaluation": {"status": "complete"},
            "generation": {"language": "ko", "stt_provider": "azure"},
            "score": {"overall_score": 88},
            "qa_feedback": {"questions": [{"question_id": "q_0", "question_index": 0, "question": "테스트 질문"}]},
        }
        odidb.finish_session(session_id=session_id, feedback=feedback_payload)
        with odidb.get_conn() as conn:
            xp = conn.execute(
                "SELECT points FROM account_xp_events WHERE user_id=? AND source_type='report' AND source_id=?",
                (user_id, session_id),
            ).fetchone()
            assert xp is not None and xp["points"] == 100

        # 5. Dashboard activity & report comparison (exercises json_extract + julianday ORDER BY)
        activity = odidb.get_dashboard_activity(user_id)
        assert isinstance(activity, dict)
        comparison = odidb.get_user_report_comparison(user_id, current_session_id=session_id)
        assert isinstance(comparison, dict)
        sessions = odidb.list_sessions_by_user(user_id)
        assert any(s["session_id"] == session_id for s in sessions)

        # 6. Answer audio BYTEA round-trip via direct insert + report_answer_audio
        wav_bytes = b"RIFF\x24\x00\x00\x00WAVEfmt "
        with odidb.get_conn() as conn:
            conn.execute(
                """INSERT INTO presentation_answer_audio
                   (evc_session_id, owner_user_id, question_index, question_id, audio_wav, odi_session_id)
                   VALUES (?, ?, ?, ?, ?, ?)""",
                (evc_id, user_id, 0, "q_0", wav_bytes, session_id),
            )
        loaded = odidb.report_answer_audio(user_id=user_id, session_id=session_id, index=0)
        assert loaded == wav_bytes

        # 6b. QA bookmark idempotency (ON CONFLICT DO NOTHING)
        odidb.set_question_bookmark(user_id, session_id, 0, True)
        odidb.set_question_bookmark(user_id, session_id, 0, True)
        assert "id:q_0" in odidb.list_question_bookmarks(user_id, session_id)

        # 7. Segment + audio recovery cleanup (exercises CAST(json_extract(...) AS INTEGER))
        odidb.save_pending_audio_recovery(
            evc_session_id=evc_id,
            owner_user_id=user_id,
            pre_session_pin=pin_code,
            recovery={"expected_step": 1, "status": "pending"},
            expires_at=odidb.utc_after_minutes(30),
        )
        odidb.upsert_presentation_segment(
            evc_session_id=evc_id,
            step=2,
            owner_user_id=user_id,
            pre_session_pin=pin_code,
            segment={"step": 2, "context": {"language": "ko"}},
            expires_at=odidb.utc_after_minutes(30),
        )
        with odidb.get_conn() as conn:
            rem = conn.execute(
                "SELECT COUNT(*) FROM presentation_audio_recoveries WHERE evc_session_id=?",
                (evc_id,),
            ).fetchone()
            assert rem[0] == 0

        # 8. Stale report job recovery & expired pre_session cleanup (exercises julianday('now', ?))
        assert isinstance(odidb.recover_stale_report_jobs(stale_minutes=5), int)
        assert isinstance(odidb.delete_expired_pre_sessions(), int)

        # 9. Demo report lookup with user_id=None (must not trigger PG IndeterminateDatatype)
        latest_unscoped = odidb.get_latest_completed_session_by_template_id(tmpl_id)
        assert latest_unscoped is not None and latest_unscoped["session_id"] == session_id
        latest_scoped = odidb.get_latest_completed_session_by_template_id(tmpl_id, user_id=user_id)
        assert latest_scoped is not None and latest_scoped["session_id"] == session_id

        # 10. FastAPI endpoints against live PostgreSQL
        from main import app
        client = TestClient(app, client=("127.0.0.1", 50000))
        assert client.get("/odi/db/health").status_code == 200
        assert client.get("/_ops/health").status_code == 200
        assert client.get("/odi/db/demo-report").status_code in (200, 404)
    finally:
        with odidb.get_conn() as conn:
            conn.execute("DELETE FROM presentation_segments WHERE evc_session_id = ?", (evc_id,))
            conn.execute("DELETE FROM users WHERE auth_id = ? OR user_id = ?", (auth_id, user_id))
