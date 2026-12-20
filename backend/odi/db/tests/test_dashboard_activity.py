import pytest
import io
import sqlite3
import wave
from uuid import uuid4
from fastapi import FastAPI
from fastapi.testclient import TestClient

from auth import JMT
from odi.db import odidb as db, router
from odi.coaching import router as coaching


@pytest.fixture
def dashboard(tmp_path, monkeypatch):
    path = tmp_path / "odi.db"
    db.init_db(db.BASE_DIR / "schema.sql", path)
    original = db.get_conn
    monkeypatch.setattr(db, "get_conn", lambda *args, **kwargs: original(path))
    monkeypatch.setattr(db, "ensure_report_schema", lambda *args, **kwargs: None)
    monkeypatch.setattr(JMT, "SECRET_KEY", "dashboard-test-key")
    monkeypatch.setattr(JMT, "ALGORITHM", "HS256")
    app = FastAPI()
    app.include_router(router.router)
    app.include_router(coaching.router)
    client = TestClient(app)
    for user_id in ("one", "other"):
        db.create_user(user_id, {"profile": {"nickname": user_id}})
    return client


def sign_in(client, user_id):
    client.cookies.set("odi_token", JMT.make_jwt(user_id, {"user_id": user_id}, ["user_id"]))


def test_xp_rewards_completion_once_and_keeps_earned_points(dashboard):
    sign_in(dashboard, "one")

    def xp():
        return dashboard.get("/db/me").json()["user"]["experience"]

    assert xp() == {"total_xp": 0, "level": 1, "current_exp": 0, "next_level_exp": 300}
    feedback = {"score": {"overall_score": 80}}
    presentation = db.create_session_with_snapshot("one", {"type": "presentation"}, feedback=feedback)
    assert xp()["total_xp"] == 100
    db.create_session_with_snapshot("one", {"type": "interview"}, feedback=feedback)
    running = db.create_session_with_snapshot("one", {"type": "interview"}, state="running")
    missing_feedback = db.create_session_with_snapshot("one", {"type": "interview"})
    db.create_session_with_snapshot("one", {"type": "presentation"})
    for state in ("failed", "cancelled"):
        db.create_session_with_snapshot("one", {"type": "interview"}, feedback=feedback, state=state)
    db.create_session_with_snapshot("one", {"type": "other"}, feedback=feedback)
    assert xp() == {"total_xp": 200, "level": 1, "current_exp": 200, "next_level_exp": 300}

    for _ in range(2):
        db.finish_session(running, feedback)
    with db.get_conn() as conn:
        conn.execute("UPDATE sessions SET feedback=feedback WHERE session_id=?", (presentation,))
        conn.execute("INSERT INTO practice_attempts(attempt_id,user_id,metric_id,state,duration_seconds,created_at) VALUES('xp-attempt','one','speech_rate','queued',20,?)", (db.utc_now(),))
        conn.execute("UPDATE practice_attempts SET state='failed' WHERE attempt_id='xp-attempt'")
    assert xp() == {"total_xp": 300, "level": 2, "current_exp": 0, "next_level_exp": 300}

    for _ in range(2):
        db.finish_session(missing_feedback, feedback)
    assert xp()["total_xp"] == 400
    with db.get_conn() as conn:
        for _ in range(2):
            conn.execute("UPDATE practice_attempts SET state='completed', score=0 WHERE attempt_id='xp-attempt'")
        conn.execute("INSERT INTO practice_attempts(attempt_id,user_id,metric_id,state,score,duration_seconds,created_at) VALUES('xp-insert','one','speech_rate','completed',60,20,?)", (db.utc_now(),))
    db.delete_session(presentation, user_id="one")
    assert xp() == {"total_xp": 460, "level": 2, "current_exp": 160, "next_level_exp": 300}

    sign_in(dashboard, "other")
    assert xp() == {"total_xp": 0, "level": 1, "current_exp": 0, "next_level_exp": 300}
    db.create_session_with_snapshot("other", {"type": "interview"}, feedback=feedback)
    assert xp()["total_xp"] == 100
    sign_in(dashboard, "one")
    assert xp()["total_xp"] == 460


def test_xp_migration_backfills_interviews_and_preserves_earned_points(tmp_path, monkeypatch):
    path = tmp_path / "legacy.db"
    schema = db.BASE_DIR / "schema.sql"
    db.init_db(schema, path)
    db.create_user("one", {"profile": {"nickname": "one"}}, auth_id="auth-one", db_path=path)
    db.create_user("other", {}, db_path=path)
    feedback = {"score": {"overall_score": 80}}

    # Restore the presentation-only rules to reproduce a previously initialized database.
    with db.get_conn(path) as conn:
        conn.executescript("""
            DROP TRIGGER xp_report_insert;
            DROP TRIGGER xp_report_update;
            CREATE TRIGGER xp_report_insert AFTER INSERT ON sessions
            WHEN NEW.state='completed' AND NEW.feedback IS NOT NULL AND json_extract(NEW.template,'$.type')='presentation'
            BEGIN
                INSERT OR IGNORE INTO account_xp_events VALUES (NEW.user_id, 'report', NEW.session_id, 100);
            END;
            CREATE TRIGGER xp_report_update AFTER UPDATE OF state, feedback ON sessions
            WHEN NEW.state='completed' AND NEW.feedback IS NOT NULL AND json_extract(NEW.template,'$.type')='presentation'
            BEGIN
                INSERT OR IGNORE INTO account_xp_events VALUES (NEW.user_id, 'report', NEW.session_id, 100);
            END;
        """)
    presentation = db.create_session_with_snapshot("one", {"type": "presentation"}, feedback=feedback, db_path=path)
    interview = db.create_session_with_snapshot("one", {"type": "interview"}, feedback=feedback, db_path=path)
    running = db.create_session_with_snapshot("one", {"type": "interview"}, state="running", db_path=path)
    missing_feedback = db.create_session_with_snapshot("one", {"type": "interview"}, db_path=path)
    with db.get_conn(path) as conn:
        # Avoid calling APIs that would run the current migration while seeding legacy data.
        conn.execute("DELETE FROM sessions WHERE session_id=?", (presentation,))
        conn.execute("INSERT INTO practice_attempts(attempt_id,user_id,metric_id,state,score,duration_seconds,created_at) VALUES('legacy-attempt','one','speech_rate','completed',0,20,?)", (db.utc_now(),))
        conn.execute("INSERT INTO presentation_answer_audio(evc_session_id,owner_user_id,question_index,question_id,audio_wav,odi_session_id) VALUES('legacy-audio','one',0,'q1',?,?)", (b"audio", interview))
        conn.execute("INSERT INTO practice_incidents(incident_id,user_id,source_session_id,evc_session_id,source_step,idempotency_key,created_at) VALUES('legacy-incident','one',?,'legacy-evc',1,'legacy-key',?)", (interview, db.utc_now()))
        audio_before = tuple(conn.execute("SELECT * FROM presentation_answer_audio").fetchone())
        incident_before = tuple(conn.execute("SELECT * FROM practice_incidents").fetchone())

    def ledger_points():
        with db.get_conn(path) as conn:
            return conn.execute("SELECT SUM(points) FROM account_xp_events WHERE user_id='one'").fetchone()[0]

    assert ledger_points() == 130

    # An interrupted trigger replacement must preserve both legacy triggers and the ledger.
    original_get_conn = db.get_conn

    def deny_trigger_creation(*args, **kwargs):
        conn = original_get_conn(*args, **kwargs)

        def authorizer(action, name, _table, _database, _source):
            if action == sqlite3.SQLITE_CREATE_TRIGGER and name == "xp_report_update":
                return sqlite3.SQLITE_DENY
            return sqlite3.SQLITE_OK

        conn.set_authorizer(authorizer)
        return conn

    with monkeypatch.context() as patch:
        patch.setattr(db, "get_conn", deny_trigger_creation)
        with pytest.raises(sqlite3.DatabaseError, match="not authorized"):
            db.ensure_report_schema(path)
    assert ledger_points() == 130

    db.create_session_with_snapshot("one", {"type": "presentation"}, feedback=feedback, db_path=path)
    running_presentation = db.create_session_with_snapshot("one", {"type": "presentation"}, state="running", db_path=path)
    db.finish_session(running_presentation, feedback, db_path=path)
    db.create_session_with_snapshot("one", {"type": "interview"}, feedback=feedback, db_path=path)
    assert ledger_points() == 330

    # The first real account read backfills both interviews, even after the interrupted migration.
    assert db.get_user_by_auth_id("auth-one", path)["experience"] == {
        "total_xp": 530, "level": 2, "current_exp": 230, "next_level_exp": 300,
    }
    for _ in range(2):
        db.init_db(schema, path)
    assert ledger_points() == 530

    for _ in range(2):
        db.finish_session(running, feedback, db_path=path)
        db.finish_session(missing_feedback, feedback, db_path=path)
    db.create_session_with_snapshot("one", {"type": "interview"}, feedback=feedback, db_path=path)
    db.init_db(schema, path)
    assert db.get_user("one", path)["experience"] == {
        "total_xp": 830, "level": 3, "current_exp": 230, "next_level_exp": 300,
    }
    assert db.get_user("other", path)["experience"]["total_xp"] == 0
    with db.get_conn(path) as conn:
        assert conn.execute("PRAGMA foreign_key_check").fetchall() == []
        assert tuple(conn.execute("SELECT * FROM presentation_answer_audio").fetchone()) == audio_before
        assert tuple(conn.execute("SELECT * FROM practice_incidents").fetchone()) == incident_before


def test_latest_report_missions_follow_completed_practice_and_keep_history(dashboard):
    sign_in(dashboard, "one")
    def missions():
        return dashboard.get("/coaching/practice").json()["missions"]
    assert missions() == {"current": [], "history": []}
    first = db.create_session_with_snapshot("one", {"type": "presentation"}, feedback={
        "generation": {"generated_at": "2026-01-01T00:00:00Z"},
        "recommended_trainings": [{"id": "training-speech_rate"}, {"id": "training-gaze"}, {"id": "training-speech_rate"}],
    })
    assert [(item["metric_id"], item["state"]) for item in missions()["current"]] == [("speech_rate", "pending")]
    with db.get_conn() as conn:
        conn.execute("""INSERT INTO practice_attempts(attempt_id,user_id,metric_id,state,score,duration_seconds,created_at,completed_at)
                        VALUES('mission','one','speech_rate','completed',60,20,'2026-01-01T01:00:00Z','2026-01-01T01:01:00Z')""")
    assert missions()["current"][0]["state"] == "completed"
    second = db.create_session_with_snapshot("one", {"type": "presentation"}, feedback={
        "generation": {"generated_at": "2026-01-02T00:00:00Z"},
        "recommended_trainings": [{"id": "training-filler_words"}],
    })
    result = missions()
    assert [(item["session_id"], item["state"]) for item in result["current"]] == [(second, "pending")]
    assert [(item["session_id"], item["state"]) for item in result["history"]] == [(first, "completed")]
    sign_in(dashboard, "other")
    assert missions() == {"current": [], "history": []}


def test_presenter_percentile_requires_unique_matching_completed_presenters(dashboard):
    def insert(user, score, suffix, language="ko-KR", policy="v1", status="complete"):
        with db.get_conn() as conn:
            conn.execute("INSERT OR IGNORE INTO users(user_id,config) VALUES(?, '{}')", (user,))
            feedback = db.json_dumps({"version": "presentation-report-v2", "score": {"overall_score": score},
                                     "generation": {"language": language, "stt_provider": "azure"}, "evaluation": {"status": status}})
            conn.execute("INSERT INTO sessions(session_id,user_id,template,feedback,state) VALUES(?,?,?,?,'completed')", (suffix,user,'{"type":"presentation"}',feedback))
            conn.execute("INSERT INTO presentation_reports(report_id,evc_session_id,odi_session_id,version,feedback_json,generator,generated_at) VALUES(?,?,?,?,?,'test',?)", (suffix,suffix,suffix,'v2',feedback,db.utc_now()))
            conn.execute("INSERT INTO presentation_report_jobs(job_id,evc_session_id,request_id,status) VALUES(?,?,?,'ready')", (suffix,suffix,suffix))
            conn.execute("INSERT INTO presentation_report_contexts(evc_session_id,owner_user_id,canonical_request_id,snapshot_hash,policy_version,provider_setup_id,expires_at) VALUES(?,?,?,'hash',?,'provider','2099-01-01')", (suffix,user,suffix,policy))
    insert("one", 80, "subject")
    for i in range(28):
        insert(f"peer-{i}", 90 if i < 5 else 80 if i < 9 else 60, f"report-{i}", language=None if i == 0 else "ko-KR")
    with db.get_conn() as conn:
        conn.execute("INSERT INTO presentation_segments(evc_session_id,step,owner_user_id,segment_json) VALUES('report-0',1,'peer-0',?)", (db.json_dumps({"context": {"language": "ko-KR"}}),))
    insert("peer-10", 60, "repeat")
    insert("language", 100, "language", language="en-US")
    insert("policy", 100, "policy", policy="v2")
    insert("partial", 100, "partial", status="partial")
    assert db.get_session("subject")["feedback"]["score"].get("presenter_percentile") is None
    insert("last", 60, "last")
    assert db.get_session("subject")["feedback"]["score"]["presenter_percentile"] == 27


def test_dashboard_uses_actual_owner_scoped_session_and_report_states(dashboard):
    client = dashboard
    url = "/db/me/dashboard-activity"
    assert client.get(url).status_code == 401
    sign_in(client, "one")
    assert client.get(url).json() == {"schedule": [], "notifications": []}

    template = {"type": "presentation", "environment": {"title": "Weekly presentation"}}
    template_id = db.create_template("one", template)
    waiting = db.create_pre_session(template_id)
    expired = db.create_pre_session(template_id, expires_minutes=-5)
    ready = db.create_session_with_snapshot("one", template, feedback={"score": {"overall_score": 80}})
    other_template = db.create_template("other", template)
    db.create_pre_session(other_template)
    db.create_session_with_snapshot("other", template, feedback={"score": {"overall_score": 95}})
    with db.get_conn() as conn:
        conn.execute("INSERT INTO presentation_report_jobs(job_id,evc_session_id,request_id,status) VALUES('failed','evc','req','failed')")
        conn.execute("""INSERT INTO presentation_report_contexts(evc_session_id,owner_user_id,canonical_request_id,
            snapshot_hash,policy_version,provider_setup_id,expires_at) VALUES('evc','one','req','hash','test','test','2099-01-01')""")

    data = client.get(url).json()
    assert [item["pin_code"] for item in data["schedule"]] == [waiting["pin_code"]]
    assert expired["pin_code"] not in [item["pin_code"] for item in data["schedule"]]
    assert {(item["status"], item["session_id"]) for item in data["notifications"]} == {("ready", ready), ("failed", None)}
    assert next(item for item in data["notifications"] if item["status"] == "ready")["title"] == "Weekly presentation"
    sign_in(client, "other")
    other = client.get(url).json()
    assert len(other["schedule"]) == len(other["notifications"]) == 1
    assert other["notifications"][0]["session_id"] != ready


def test_legacy_user_sets_and_changes_weekly_goal_without_overwriting_other_settings(dashboard):
    client = dashboard
    url = "/db/me/weekly-goal"
    assert client.put(url, json={"practice_frequency": 2}).status_code == 401
    sign_in(client, "one")
    assert client.put(url, json={"practice_frequency": 4}).status_code == 422
    for frequency in (2, 5):
        response = client.put(url, json={"practice_frequency": frequency})
        assert response.status_code == 200
        config = response.json()["user"]["config"]
        assert config["profile"] == {"nickname": "one"}
        assert config["current_goal"] == {"practice_frequency": frequency, "title": f"주 {frequency}회 연습 루틴 만들기"}
        assert client.get("/db/me").json()["user"]["config"]["current_goal"] == config["current_goal"]
    sign_in(client, "other")
    assert "current_goal" not in client.get("/db/me").json()["user"]["config"]


def test_question_bookmarks_are_idempotent_persistent_and_owner_scoped(dashboard):
    client = dashboard
    report_id = db.create_session_with_snapshot("one", {"type": "presentation"}, feedback={"qa_feedback": {"questions": [
        {"question_index": 0, "question_id": "q0", "question": "핵심 근거는 무엇인가요?"},
        {"question": "기존 질문입니다."},
    ]}})
    path = f"/db/sessions/{report_id}/qa-bookmarks"
    sign_in(client, "one")
    assert client.get(path).json() == {"question_keys": []}
    for _ in range(2):
        assert client.put(f"{path}/0").json() == {"question_key": "id:q0", "bookmarked": True}
    assert client.put(f"{path}/1").json() == {"question_key": "index:1", "bookmarked": True}
    assert client.get(path).json()["question_keys"] == ["id:q0", "index:1"]
    assert client.put(f"{path}/99").status_code == 404
    sign_in(client, "other")
    assert client.get(path).status_code == 404
    assert client.delete(f"{path}/0").status_code == 404
    sign_in(client, "one")
    for _ in range(2):
        assert client.delete(f"{path}/0").json()["bookmarked"] is False
    assert client.get(path).json()["question_keys"] == ["index:1"]


def test_answer_audio_is_report_owned_and_deleted_with_report(dashboard):
    template_id = db.create_template("one", {"type": "presentation"})
    pre = db.create_pre_session(template_id)
    pin = pre["pin_code"]
    with db.get_conn() as conn:
        conn.execute("UPDATE pre_sessions SET state='running', evc_session_id='audio-evc' WHERE pin_code=?", (pin,))
    wav = io.BytesIO()
    with wave.open(wav, "wb") as stream:
        stream.setparams((1, 2, 16000, 0, "NONE", "not compressed"))
        stream.writeframes(b"\x00\x01" * 16000)
    audio = wav.getvalue()
    for _ in range(2):
        db.save_presentation_qa(evc_session_id="audio-evc", owner_user_id="one", pre_session_pin=pin,
                                state={}, answer_audio=(0, "q1", audio))
    report_id = db.finish_linked_pre_session(pin_code=pin, user_id="one", template_id=template_id, evc_session_id="audio-evc",
        feedback={"qa_feedback": {"questions": [{"question_index": 0, "question_id": "q1", "question": "질문"}, {"question_index": 1, "question": "예전 질문"}]}})
    url = f"/db/sessions/{report_id}/qa-audio"
    sign_in(dashboard, "one")
    assert dashboard.get(url).json() == {"question_indices": [0]}
    response = dashboard.get(f"{url}/0")
    assert response.content == audio and response.headers["content-type"] == "audio/wav"
    assert dashboard.get(f"{url}/1").status_code == 404
    sign_in(dashboard, "other")
    assert dashboard.get(f"{url}/0").status_code == 404
    db.delete_session(report_id, user_id="one")
    with db.get_conn() as conn:
        assert conn.execute("SELECT COUNT(*) FROM presentation_answer_audio").fetchone()[0] == 0


def test_exact_question_practice_passes_the_owned_question_to_assessment(dashboard, monkeypatch):
    client = dashboard
    question = "실제 발표의 핵심 근거는 무엇인가요?"
    report_id = db.create_session_with_snapshot("one", {"type": "presentation"}, feedback={"qa_feedback": {"questions": [
        {"question_index": 0, "question_id": "q0", "question": question},
    ]}})
    payload = {"metric_id": "qa_answer_structure", "source_session_id": report_id, "source_question_index": 0}
    sign_in(client, "other")
    assert client.post("/coaching/practice/runs", json=payload).status_code == 404
    sign_in(client, "one")
    assert client.post("/coaching/practice/runs", json={**payload, "source_question_index": 1}).status_code == 404
    result = client.post("/coaching/practice/runs", json=payload).json()
    assert result["source_question"]["text"] == question
    run_id = result["run_id"]
    assert client.get(f"/coaching/practice/runs/{run_id}").json()["source_question"]["key"] == "id:q0"
    heard = []

    async def analyze(attempt_id, audio, metric, duration, target, question_text, english=False):
        heard.append(question_text)
        with db.get_conn() as conn:
            conn.execute("UPDATE practice_attempts SET state='completed',score=85,completed_at=? WHERE attempt_id=?", (db.utc_now(), attempt_id))

    monkeypatch.setattr(coaching, "analyze_attempt", analyze)
    audio = io.BytesIO()
    with wave.open(audio, "wb") as wav:
        wav.setnchannels(1)
        wav.setsampwidth(2)
        wav.setframerate(16000)
        wav.writeframes(b"\x01\x00" * 16000)
    response = client.post("/coaching/practice/attempts", data={"attempt_id": str(uuid4()), "metric_id": "qa_answer_structure", "run_id": run_id, "stage": "baseline"}, files={"audio": ("answer.wav", audio.getvalue(), "audio/wav")})
    assert response.status_code == 200
    assert heard == [question]
    run = client.get(f"/coaching/practice/runs/{run_id}").json()
    assert run["stages"][0]["score"] == 85
    assert client.get("/coaching/practice").json()["attempts"][0]["metric_id"] == "qa_answer_structure"
