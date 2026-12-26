# odi/db/odidb.py

import hashlib
import json
import os
import random
import sqlite3
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any
from uuid import uuid4

from odi.db.pg_adapter import PgConnection, resolve_postgres_dsn

BASE_DIR = Path(__file__).resolve().parent
DB_PATH = Path(os.environ.get("REHEAR_ODI_DB_PATH", str(BASE_DIR / "odi.db"))).resolve()
_REPORT_SCHEMA_READY: set[str] = set()
SESSION_MEDIA_VERSION = "session-media-v1"


def _parse_int_score(value: Any) -> int | None:
    if isinstance(value, bool):
        return None
    if isinstance(value, int):
        return value
    if isinstance(value, str) and value.isdigit():
        return int(value)
    return None


def utc_now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def utc_after_minutes(minutes: int) -> str:
    return (
        datetime.now(timezone.utc) + timedelta(minutes=minutes)
    ).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def make_id(prefix: str) -> str:
    return f"{prefix}_{uuid4().hex[:12]}"


def json_dumps(data: dict[str, Any] | list[Any]) -> str:
    return json.dumps(data, ensure_ascii=False, separators=(",", ":"))


def json_loads_or_none(value: str | None) -> Any:
    if value is None:
        return None
    return json.loads(value)


def bind_feedback_media(
    feedback: dict[str, Any],
    session_id: str,
) -> dict[str, Any]:
    """Return a copy with media explicitly bound to its owning ODI session.

    Legacy reports without ``media`` stay byte-shape compatible. Existing and
    unknown media keys are preserved so this can be rolled out incrementally.
    """
    bound = json.loads(json.dumps(feedback))
    media = bound.get("media")
    if not isinstance(media, dict):
        return bound

    media["version"] = SESSION_MEDIA_VERSION
    media["session_id"] = session_id
    return bound


def get_conn(db_path: Path | str = DB_PATH) -> sqlite3.Connection | PgConnection:
    dsn = resolve_postgres_dsn(db_path, DB_PATH)
    if dsn is not None:
        return PgConnection(dsn)
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def init_db(schema_path: str | Path = "odi/db/schema.sql", db_path: Path | str = DB_PATH) -> None:
    dsn = resolve_postgres_dsn(db_path, DB_PATH)
    if dsn is not None:
        pg_schema = (BASE_DIR / "postgres_schema.sql").read_text(encoding="utf-8")
        with get_conn(db_path) as conn:
            conn.executescript(pg_schema)
            conn.execute("UPDATE pre_sessions SET template_snapshot = (SELECT template FROM templates WHERE templates.template_id = pre_sessions.template_id) WHERE template_snapshot IS NULL")
            conn.execute("""UPDATE templates SET
                use_count=(SELECT COUNT(*) FROM sessions s WHERE s.template_id=templates.template_id),
                last_used_at=(SELECT MAX(COALESCE(s.ended_at,s.created_at)) FROM sessions s WHERE s.template_id=templates.template_id)
                WHERE use_count=0 AND last_used_at IS NULL AND EXISTS(SELECT 1 FROM sessions s WHERE s.template_id=templates.template_id)""")
        return

    schema = Path(schema_path).read_text(encoding="utf-8")

    with get_conn(db_path) as conn:
        conn.executescript(schema)
        for table, fields in {
            "templates": {"create_request_hash": "TEXT", "version": "INTEGER NOT NULL DEFAULT 1", "last_used_at": "TEXT", "use_count": "INTEGER NOT NULL DEFAULT 0"},
            "presentation_segments": {"analysis_origin": "TEXT CHECK (analysis_origin IS NULL OR analysis_origin = 'evc_live')"},
            "practice_attempts": {"request_hash": "TEXT"},
            "practice_runs": {"source_question_index": "INTEGER", "source_question_key": "TEXT"},
            "pre_sessions": {"template_snapshot": "TEXT", "request_key": "TEXT", "request_hash": "TEXT", "evc_session_id": "TEXT"},
        }.items():
            existing = {row[1] for row in conn.execute(f"PRAGMA table_info({table})")}
            for name, definition in fields.items():
                if name not in existing:
                    conn.execute(f"ALTER TABLE {table} ADD COLUMN {name} {definition}")
        conn.execute("UPDATE pre_sessions SET template_snapshot = (SELECT template FROM templates WHERE templates.template_id = pre_sessions.template_id) WHERE template_snapshot IS NULL")
        conn.execute("""UPDATE templates SET
            use_count=(SELECT COUNT(*) FROM sessions s WHERE s.template_id=templates.template_id),
            last_used_at=(SELECT MAX(COALESCE(s.ended_at,s.created_at)) FROM sessions s WHERE s.template_id=templates.template_id)
            WHERE use_count=0 AND last_used_at IS NULL AND EXISTS(SELECT 1 FROM sessions s WHERE s.template_id=templates.template_id)""")
        conn.execute("CREATE UNIQUE INDEX IF NOT EXISTS idx_pre_request ON pre_sessions(request_key) WHERE request_key IS NOT NULL")


def ensure_report_schema(db_path: Path | str = DB_PATH) -> None:
    dsn = resolve_postgres_dsn(db_path, DB_PATH)
    key = f"pg:{dsn}" if dsn is not None else str(Path(db_path).resolve())
    if key in _REPORT_SCHEMA_READY:
        return
    init_db(schema_path=BASE_DIR / "schema.sql", db_path=db_path if dsn is not None else Path(db_path).resolve())
    _REPORT_SCHEMA_READY.add(key)


def validate_json_owner(data: dict[str, Any], owner_id: str) -> None:
    json_owner_id = data.get("owner_id")

    if json_owner_id is not None and str(json_owner_id) != str(owner_id):
        raise ValueError(f"JSON owner_id가 DB owner_id와 다릅니다. json={json_owner_id}, db={owner_id}")


def create_user(
    user_id: str,
    config: dict[str, Any],
    auth_id: str | None = None,
    recent_template: dict[str, Any] | None = None,
    db_path: Path = DB_PATH,
) -> None:
    validate_json_owner(config, user_id)

    with get_conn(db_path) as conn:
        conn.execute(
            """
            INSERT INTO users (user_id, auth_id, recent_template, config)
            VALUES (?, ?, ?, ?)
            """,
            (
                user_id,
                auth_id,
                json_dumps(recent_template) if recent_template is not None else None,
                json_dumps(config),
            ),
        )


def get_user(user_id: str, db_path: Path = DB_PATH) -> dict[str, Any] | None:
    ensure_report_schema(db_path)
    with get_conn(db_path) as conn:
        row = conn.execute(
            """
            SELECT user_id, auth_id, recent_template, config, created_at, updated_at,
                   (SELECT COALESCE(SUM(points), 0) FROM account_xp_events WHERE user_id=users.user_id) AS total_xp
            FROM users
            WHERE user_id = ?
            """,
            (user_id,),
        ).fetchone()

    if row is None:
        return None

    config = json.loads(row["config"])
    comparison = get_user_report_comparison(str(row["user_id"]), db_path=db_path)
    account_average = comparison.get("account_average")
    if account_average:
        config.setdefault("dashboard", {})["average_score"] = account_average["overall_score"]
        config.setdefault("statistics", {})["session_count"] = account_average["session_count"]

    return {
        "user_id": row["user_id"],
        "auth_id": row["auth_id"],
        "recent_template": json_loads_or_none(row["recent_template"]),
        "config": config,
        "experience": experience_progress(row["total_xp"]),
        "created_at": row["created_at"],
        "updated_at": row["updated_at"],
    }


def get_user_by_auth_id(auth_id: str, db_path: Path = DB_PATH) -> dict[str, Any] | None:
    ensure_report_schema(db_path)
    with get_conn(db_path) as conn:
        row = conn.execute(
            """
            SELECT user_id, auth_id, recent_template, config, created_at, updated_at,
                   (SELECT COALESCE(SUM(points), 0) FROM account_xp_events WHERE user_id=users.user_id) AS total_xp
            FROM users
            WHERE auth_id = ?
            """,
            (auth_id,),
        ).fetchone()

    if row is None:
        return None

    config = json.loads(row["config"])
    comparison = get_user_report_comparison(str(row["user_id"]), db_path=db_path)
    account_average = comparison.get("account_average")
    if account_average:
        config.setdefault("dashboard", {})["average_score"] = account_average["overall_score"]
        config.setdefault("statistics", {})["session_count"] = account_average["session_count"]

    return {
        "user_id": row["user_id"],
        "auth_id": row["auth_id"],
        "recent_template": json_loads_or_none(row["recent_template"]),
        "config": config,
        "experience": experience_progress(row["total_xp"]),
        "created_at": row["created_at"],
        "updated_at": row["updated_at"],
    }


def get_or_create_user_by_auth_id(
    auth_id: str,
    config: dict[str, Any],
    recent_template: dict[str, Any] | None = None,
    db_path: Path = DB_PATH,
) -> dict[str, Any] | None:
    user_id = f"user_{uuid4().hex}"
    if recent_template is not None and str(recent_template.get("owner_id")) == auth_id:
        recent_template = {**recent_template, "owner_id": user_id}
    with get_conn(db_path) as conn:
        conn.execute(
            """
            INSERT INTO users (user_id, auth_id, recent_template, config)
            VALUES (?, ?, ?, ?)
            ON CONFLICT (auth_id) DO NOTHING
            """,
            (
                user_id,
                auth_id,
                json_dumps(recent_template) if recent_template is not None else None,
                json_dumps({**config, "owner_id": user_id}),
            ),
        )
    return get_user_by_auth_id(auth_id, db_path)


def experience_progress(total_xp: int) -> dict[str, int]:
    level, current = divmod(total_xp, 300)
    return {"total_xp": total_xp, "level": level + 1, "current_exp": current, "next_level_exp": 300}


def get_dashboard_activity(user_id: str, db_path: Path = DB_PATH) -> dict[str, Any]:
    ensure_report_schema(db_path)
    with get_conn(db_path) as conn:
        schedules = conn.execute(
            """SELECT p.pin_code, p.state, p.created_at, p.expires_at,
                      COALESCE(json_extract(p.template_snapshot,'$.environment.title'),
                               json_extract(p.template_snapshot,'$.environment.position'),
                               json_extract(t.template,'$.environment.title'),
                               json_extract(t.template,'$.environment.position')) AS title
               FROM pre_sessions p JOIN templates t ON t.template_id=p.template_id
               WHERE t.owner_id=? AND (p.state='running' OR
                     (p.state='waiting' AND julianday(p.expires_at)>julianday('now')))
               ORDER BY julianday(p.created_at) DESC, p.pin_code DESC LIMIT 50""",
            (user_id,),
        ).fetchall()
        notifications = conn.execute(
            """SELECT session_id AS id, session_id, 'ready' AS status,
                      COALESCE(ended_at,created_at) AS created_at,
                      COALESCE(json_extract(template,'$.environment.title'),
                               json_extract(template,'$.environment.position')) AS title
               FROM sessions WHERE user_id=? AND state='completed' AND feedback IS NOT NULL
               UNION ALL
               SELECT j.job_id, NULL, 'failed', COALESCE(j.finished_at,j.updated_at), NULL
               FROM presentation_report_jobs j
               JOIN presentation_report_contexts c ON c.canonical_request_id=j.request_id
               WHERE c.owner_user_id=? AND j.status='failed'
               ORDER BY created_at DESC LIMIT 50""",
            (user_id, user_id),
        ).fetchall()
    return {"schedule": [dict(row) for row in schedules], "notifications": [dict(row) for row in notifications]}


def owned_report_questions(conn, user_id: str, session_id: str) -> list[dict[str, Any]]:
    row = conn.execute("SELECT feedback FROM sessions WHERE session_id=? AND user_id=? AND state='completed'",
                       (session_id, user_id)).fetchone()
    if row is None or row["feedback"] is None:
        raise LookupError("리포트를 찾을 수 없습니다.")
    feedback = json.loads(row["feedback"])
    questions = (feedback.get("qa_feedback") or {}).get("questions", feedback.get("qa_history", []))
    result = []
    for index, question in enumerate(questions or []):
        if not isinstance(question, dict) or not str(question.get("question") or "").strip():
            continue
        question_index = question.get("question_index")
        if not isinstance(question_index, int):
            question_index = index
        question_id = question.get("question_id")
        key = f"id:{question_id}" if question_id else f"index:{question_index}"
        result.append({"index": question_index, "key": key, "text": question["question"]})
    return result


def set_question_bookmark(user_id: str, session_id: str, question_index: int, bookmarked: bool, db_path: Path = DB_PATH) -> dict[str, Any]:
    ensure_report_schema(db_path)
    with get_conn(db_path) as conn:
        conn.execute("BEGIN IMMEDIATE")
        questions = [q for q in owned_report_questions(conn, user_id, session_id) if q["index"] == question_index]
        if len(questions) != 1:
            raise LookupError("질문을 찾을 수 없습니다.")
        key = questions[0]["key"]
        if bookmarked:
            conn.execute("INSERT INTO qa_bookmarks(user_id,session_id,question_key) VALUES(?,?,?) ON CONFLICT DO NOTHING", (user_id, session_id, key))
        else:
            conn.execute("DELETE FROM qa_bookmarks WHERE user_id=? AND session_id=? AND question_key=?", (user_id, session_id, key))
    return {"question_key": key, "bookmarked": bookmarked}


def list_question_bookmarks(user_id: str, session_id: str, db_path: Path = DB_PATH) -> list[str]:
    ensure_report_schema(db_path)
    with get_conn(db_path) as conn:
        valid_keys = {question["key"] for question in owned_report_questions(conn, user_id, session_id)}
        rows = conn.execute("SELECT question_key FROM qa_bookmarks WHERE user_id=? AND session_id=? ORDER BY question_key", (user_id, session_id)).fetchall()
    return [r["question_key"] for r in rows if r["question_key"] in valid_keys]


def update_user_config(
    user_id: str,
    config: dict[str, Any],
    db_path: Path = DB_PATH,
) -> None:
    validate_json_owner(config, user_id)

    with get_conn(db_path) as conn:
        cur = conn.execute(
            """
            UPDATE users
            SET config = ?
            WHERE user_id = ?
            """,
            (json_dumps(config), user_id),
        )

        if cur.rowcount == 0:
            raise ValueError(f"존재하지 않는 user_id입니다: {user_id}")


def update_weekly_goal(user_id: str, practice_frequency: int, db_path: Path = DB_PATH) -> None:
    with get_conn(db_path) as conn:
        conn.execute("BEGIN IMMEDIATE")
        row = conn.execute("SELECT config FROM users WHERE user_id=?", (user_id,)).fetchone()
        if row is None:
            raise ValueError("사용자를 찾을 수 없습니다.")
        config = json.loads(row["config"])
        previous = config.get("current_goal")
        goal = previous if isinstance(previous, dict) else {}
        goal.update(practice_frequency=practice_frequency, title=f"주 {practice_frequency}회 연습 루틴 만들기")
        goal.pop("remaining_sessions", None)
        config["current_goal"] = goal
        conn.execute("UPDATE users SET config=? WHERE user_id=?", (json_dumps(config), user_id))


def update_recent_template(
    user_id: str,
    template: dict[str, Any] | None,
    db_path: Path = DB_PATH,
) -> None:
    if template is not None:
        validate_json_owner(template, user_id)

    with get_conn(db_path) as conn:
        cur = conn.execute(
            """
            UPDATE users
            SET recent_template = ?
            WHERE user_id = ?
            """,
            (json_dumps(template) if template is not None else None, user_id),
        )

        if cur.rowcount == 0:
            raise ValueError(f"존재하지 않는 user_id입니다: {user_id}")


def create_template(
    owner_id: str,
    template: dict[str, Any],
    template_id: str | None = None,
    db_path: Path = DB_PATH,
) -> str:
    validate_json_owner(template, owner_id)

    # snapshot은 항상 새로운 template_id를 갖는다.
    if template_id is None:
        template_id = make_id("template")

    template = json.loads(json.dumps(template))

    template["id"] = template_id
    template["template_id"] = template_id
    template["owner_id"] = owner_id

    with get_conn(db_path) as conn:
        conn.execute(
            """
            INSERT INTO templates (template_id, owner_id, template)
            VALUES (?, ?, ?)
            """,
            (
                template_id,
                owner_id,
                json_dumps(template),
            ),
        )

    return template_id


def get_template(template_id: str, db_path: Path = DB_PATH) -> dict[str, Any] | None:
    with get_conn(db_path) as conn:
        row = conn.execute(
            """
            SELECT template_id, owner_id, template, created_at, updated_at, version, last_used_at, use_count
            FROM templates
            WHERE template_id = ?
            """,
            (template_id,),
        ).fetchone()

    if row is None:
        return None

    return {
        "template_id": row["template_id"],
        "owner_id": row["owner_id"],
        "template": {**json.loads(row["template"]), "version": row["version"]},
        "version": row["version"], "last_used_at": row["last_used_at"], "use_count": row["use_count"],
        "created_at": row["created_at"],
        "updated_at": row["updated_at"],
    }


def list_templates_by_owner(owner_id: str, db_path: Path = DB_PATH) -> list[dict[str, Any]]:
    with get_conn(db_path) as conn:
        rows = conn.execute(
            """
            SELECT template_id, owner_id, template, created_at, updated_at, version, last_used_at, use_count
            FROM templates
            WHERE owner_id = ?
            ORDER BY updated_at DESC
            """,
            (owner_id,),
        ).fetchall()

    return [
        {
            "template_id": row["template_id"],
            "owner_id": row["owner_id"],
            "template": {**json.loads(row["template"]), "version": row["version"]},
        "version": row["version"], "last_used_at": row["last_used_at"], "use_count": row["use_count"],
            "created_at": row["created_at"],
            "updated_at": row["updated_at"],
        }
        for row in rows
    ]


def update_template(
    template_id: str,
    template: dict[str, Any],
    db_path: Path = DB_PATH,
) -> None:
    with get_conn(db_path) as conn:
        row = conn.execute(
            """
            SELECT owner_id
            FROM templates
            WHERE template_id = ?
            """,
            (template_id,),
        ).fetchone()

        if row is None:
            raise ValueError(f"존재하지 않는 template_id입니다: {template_id}")

        validate_json_owner(template, row["owner_id"])

        template["id"] = template_id
        template["owner_id"] = row["owner_id"]

        conn.execute(
            """
            UPDATE templates
            SET template = ?
            WHERE template_id = ?
            """,
            (json_dumps(template), template_id),
        )


def delete_template(template_id: str, db_path: Path = DB_PATH) -> None:
    with get_conn(db_path) as conn:
        conn.execute(
            """
            DELETE FROM templates
            WHERE template_id = ?
            """,
            (template_id,),
        )


def clone_recent_template_to_template(
    user_id: str,
    db_path: Path = DB_PATH,
) -> str:
    user = get_user(user_id, db_path=db_path)

    if user is None:
        raise ValueError(f"존재하지 않는 user_id입니다: {user_id}")

    recent_template = user.get("recent_template")

    if recent_template is None:
        raise ValueError("recent_template이 없습니다.")

    new_template_id = make_id("template")
    recent_template["id"] = new_template_id
    recent_template["owner_id"] = user_id

    template_id = create_template(
        owner_id=user_id,
        template=recent_template,
        template_id=new_template_id,
        db_path=db_path,
    )

    saved_template = get_template(template_id, db_path=db_path)

    if saved_template is None:
        raise ValueError("템플릿 저장 후 조회에 실패했습니다.")

    update_recent_template(
        user_id=user_id,
        template=saved_template["template"],
        db_path=db_path,
    )

    return template_id


def generate_unique_pin(db_path: Path = DB_PATH) -> str:
    with get_conn(db_path) as conn:
        for _ in range(100):
            pin_code = f"{random.randint(0, 9999):04d}"
            row = conn.execute(
                """
                SELECT pin_code
                FROM pre_sessions
                WHERE pin_code = ?
                """,
                (pin_code,),
            ).fetchone()

            if row is None:
                return pin_code

    raise RuntimeError("사용 가능한 4자리 핀번호를 생성하지 못했습니다.")


def create_pre_session(
    template_id: str,
    expires_minutes: int = 30,
    db_path: Path = DB_PATH,
) -> dict[str, Any]:
    pin_code = generate_unique_pin(db_path=db_path)
    expires_at = utc_after_minutes(expires_minutes)

    with get_conn(db_path) as conn:
        conn.execute(
            """
            INSERT INTO pre_sessions (pin_code, template_id, state, expires_at, template_snapshot)
            VALUES (?, ?, 'waiting', ?, (SELECT template FROM templates WHERE template_id = ?))
            """,
            (pin_code, template_id, expires_at, template_id),
        )

    pre_session = get_pre_session_by_pin(pin_code, db_path=db_path)

    if pre_session is None:
        raise ValueError("pre_session 생성 후 조회에 실패했습니다.")

    return pre_session


def get_pre_session_by_pin(pin_code: str, db_path: Path = DB_PATH) -> dict[str, Any] | None:
    with get_conn(db_path) as conn:
        row = conn.execute(
            """
            SELECT pin_code, template_id, session_id,
                   CASE WHEN state='waiting' AND julianday(expires_at)<=julianday('now') THEN 'expired' ELSE state END AS state,
                   expires_at, created_at, template_snapshot, request_hash
            FROM pre_sessions
            WHERE pin_code = ?
            """,
            (pin_code,),
        ).fetchone()

    if row is None:
        return None

    report_job = get_report_job_by_pre_session_pin(pin_code, db_path=db_path)
    return {
        "pin_code": row["pin_code"],
        "template_snapshot": json_loads_or_none(row["template_snapshot"]),
        "request_hash": row["request_hash"],
        "template_id": row["template_id"],
        "session_id": row["session_id"],
        "state": row["state"],
        "expires_at": row["expires_at"],
        "created_at": row["created_at"],
        "report_status": report_job["status"] if report_job else "not_started",
        "report_error": report_job.get("error_code") if report_job else None,
    }


def update_pre_session_state(
    pin_code: str,
    state: str,
    db_path: Path = DB_PATH,
) -> None:
    with get_conn(db_path) as conn:
        cur = conn.execute(
            """
            UPDATE pre_sessions
            SET state = ?
            WHERE pin_code = ?
            """,
            (state, pin_code),
        )

        if cur.rowcount == 0:
            raise ValueError(f"존재하지 않는 pin_code입니다: {pin_code}")


def claim_pre_session(pin_code: str, db_path: Path = DB_PATH) -> None:
    with get_conn(db_path) as conn:
        cur = conn.execute(
            """
            UPDATE pre_sessions
            SET state = 'running'
            WHERE pin_code = ? AND state = 'waiting' AND session_id IS NULL AND expires_at > ?
            """,
            (pin_code, utc_now()),
        )
        if cur.rowcount != 1:
            raise ValueError("pre-session is not available")


def cancel_waiting_pre_session(pin_code: str, db_path: Path = DB_PATH) -> None:
    with get_conn(db_path) as conn:
        cur = conn.execute(
            """UPDATE pre_sessions SET state='cancelled'
               WHERE pin_code=? AND state IN ('waiting','cancelled') AND session_id IS NULL
               AND evc_session_id IS NULL""", (pin_code,))
        if cur.rowcount != 1:
            raise ValueError("pre-session is not waiting")


def release_pre_session_claim(pin_code: str, db_path: Path = DB_PATH) -> None:
    with get_conn(db_path) as conn:
        conn.execute(
            "UPDATE pre_sessions SET state = 'waiting' WHERE pin_code = ? AND state = 'running' AND session_id IS NULL",
            (pin_code,),
        )


def bind_pre_session_evc(pin_code: str, evc_session_id: str, db_path: Path = DB_PATH) -> None:
    ensure_report_schema(db_path)
    with get_conn(db_path) as conn:
        cur = conn.execute(
            "UPDATE pre_sessions SET evc_session_id = ? WHERE pin_code = ? AND state = 'running' AND session_id IS NULL AND evc_session_id IS NULL",
            (evc_session_id, pin_code),
        )
        if cur.rowcount != 1:
            raise ValueError("pre-session cannot be bound")


def finish_linked_pre_session(
    *,
    pin_code: str,
    user_id: str,
    template_id: str,
    feedback: dict[str, Any],
    evc_session_id: str | None = None,
    report_request_id: str | None = None,
    report_lease_token: str | None = None,
    db_path: Path = DB_PATH,
) -> str:
    ensure_report_schema(db_path)
    session_id = make_id("session")
    feedback = bind_feedback_media(feedback, session_id)
    now = utc_now()
    with get_conn(db_path) as conn:
        conn.execute("BEGIN IMMEDIATE")
        if report_lease_token is not None:
            owned = _require_report_binding(conn, pin_code, user_id, template_id, evc_session_id)
            if owned["session_id"] is None and conn.execute(
                """SELECT 1 FROM presentation_report_contexts
                   WHERE evc_session_id = ? AND owner_user_id = ? AND canonical_request_id = ?
                     AND lease_token = ? AND lease_until > ?""",
                (evc_session_id, user_id, report_request_id, report_lease_token, utc_now()),
            ).fetchone() is None:
                raise ReportLeaseError("report generation lease is no longer current")
        pre_session = conn.execute(
            "SELECT template_id, session_id, state, template_snapshot FROM pre_sessions WHERE pin_code = ?",
            (pin_code,),
        ).fetchone()
        if pre_session is None:
            raise ValueError("pre-session does not exist")
        if pre_session["template_id"] != template_id:
            raise ValueError("pre-session template does not match EVC session")
        if pre_session["session_id"] is not None:
            return str(pre_session["session_id"])
        if pre_session["state"] != "running":
            raise ValueError("pre-session is not running")
        template = conn.execute(
            "SELECT owner_id, template FROM templates WHERE template_id = ?",
            (template_id,),
        ).fetchone()
        if template is None or str(template["owner_id"]) != str(user_id):
            raise ValueError("template owner does not match EVC session")
        if report_lease_token is None and conn.execute(
            """SELECT 1 FROM presentation_report_contexts c JOIN pre_sessions p ON p.evc_session_id = c.evc_session_id
               WHERE p.pin_code = ? AND c.owner_user_id = ? AND c.lease_until > ?""",
            (pin_code, user_id, utc_now()),
        ).fetchone() is not None:
            raise ReportLeaseError("report is already being generated")
        conn.execute(
            """
            INSERT INTO sessions (
                session_id, user_id, template_id, template, feedback, state, started_at, ended_at
            ) VALUES (?, ?, ?, ?, ?, 'completed', ?, ?)
            """,
            (session_id, user_id, template_id, pre_session["template_snapshot"] or template["template"], json_dumps(feedback), now, now),
        )
        updated = conn.execute(
            """
            UPDATE pre_sessions SET session_id = ?, state = 'finished'
            WHERE pin_code = ? AND state = 'running' AND session_id IS NULL
            """,
            (session_id, pin_code),
        )
        if updated.rowcount != 1:
            raise ValueError("pre-session changed while report was being stored")
        if evc_session_id:
            conn.execute("""UPDATE presentation_answer_audio SET odi_session_id=?, expires_at=NULL
                            WHERE evc_session_id=? AND owner_user_id=? AND odi_session_id IS NULL""",
                         (session_id, evc_session_id, user_id))
            conn.execute(
                """
                INSERT INTO presentation_reports (
                    report_id, evc_session_id, odi_session_id, version, feedback_json,
                    generator, generated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(evc_session_id) DO UPDATE SET
                    odi_session_id = excluded.odi_session_id,
                    version = excluded.version,
                    feedback_json = excluded.feedback_json,
                    generator = excluded.generator,
                    generated_at = excluded.generated_at
                """,
                (
                    make_id("report"), evc_session_id, session_id,
                    str(feedback.get("version", "presentation-report-v1")),
                    json_dumps(feedback),
                    str((feedback.get("generation") or {}).get("generator", "unknown")),
                    str((feedback.get("generation") or {}).get("generated_at", now)),
                ),
            )
        if report_request_id:
            conn.execute(
                """
                UPDATE presentation_report_jobs
                SET status = 'ready', odi_session_id = ?, finished_at = ?, error_code = NULL
                WHERE request_id = ?
                """,
                (session_id, now, report_request_id),
            )
        if report_lease_token is not None:
            generation = feedback.get("generation") or {}
            summary = {"generator": generation.get("generator"), "warnings": generation.get("warnings", [])}
            conn.execute(
                """UPDATE presentation_report_contexts SET snapshot_json = NULL,
                   lease_token = NULL, lease_until = NULL, run_summary_json = ?
                   WHERE evc_session_id = ? AND lease_token = ?""",
                (json_dumps(summary), evc_session_id, report_lease_token),
            )
    return session_id


def upsert_presentation_segment(
    *,
    evc_session_id: str,
    step: int,
    segment: dict[str, Any],
    owner_user_id: str | None = None,
    pre_session_pin: str | None = None,
    analysis_origin: str | None = None,
    expires_at: str | None = None,
    db_path: Path = DB_PATH,
) -> None:
    ensure_report_schema(db_path)
    if analysis_origin not in (None, "evc_live"):
        raise ValueError("unsupported analysis origin")
    with get_conn(db_path) as conn:
        conn.execute(
            """
            INSERT INTO presentation_segments (
                evc_session_id, step, owner_user_id, pre_session_pin, analysis_origin, segment_json, expires_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(evc_session_id, step) DO UPDATE SET
                segment_json = excluded.segment_json,
                analysis_origin = excluded.analysis_origin,
                expires_at = excluded.expires_at
            """,
            (evc_session_id, step, owner_user_id, pre_session_pin, analysis_origin, json_dumps(segment), expires_at),
        )
        conn.execute("DELETE FROM presentation_audio_recoveries WHERE evc_session_id=? AND CAST(json_extract(recovery_json, '$.expected_step') AS INTEGER)=?",
                     (evc_session_id, step - 1))


def save_pending_audio_recovery(*, evc_session_id: str, owner_user_id: str, pre_session_pin: str,
                                recovery: dict[str, Any], expires_at: str, db_path: Path = DB_PATH) -> None:
    ensure_report_schema(db_path)
    with get_conn(db_path) as conn:
        _check_qa_owner(conn, owner_user_id, pre_session_pin)
        conn.execute(
            """INSERT INTO presentation_audio_recoveries
               (evc_session_id, owner_user_id, pre_session_pin, recovery_json, expires_at)
               VALUES (?, ?, ?, ?, ?)
               ON CONFLICT(evc_session_id) DO UPDATE SET recovery_json=excluded.recovery_json,
                   expires_at=excluded.expires_at""",
            (evc_session_id, owner_user_id, pre_session_pin, json_dumps(recovery), expires_at),
        )


def get_pending_audio_recovery(evc_session_id: str, owner_user_id: str, pre_session_pin: str,
                               db_path: Path = DB_PATH) -> dict[str, Any] | None:
    ensure_report_schema(db_path)
    with get_conn(db_path) as conn:
        row = conn.execute(
            """SELECT recovery_json FROM presentation_audio_recoveries WHERE evc_session_id=?
               AND owner_user_id=? AND pre_session_pin=?""",
            (evc_session_id, owner_user_id, pre_session_pin),
        ).fetchone()
    return json.loads(row["recovery_json"]) if row else None


def clear_pending_audio_recovery(evc_session_id: str, db_path: Path = DB_PATH) -> None:
    ensure_report_schema(db_path)
    with get_conn(db_path) as conn:
        conn.execute("DELETE FROM presentation_audio_recoveries WHERE evc_session_id=?", (evc_session_id,))


def _check_qa_owner(conn, owner_user_id: str, pre_session_pin: str) -> None:
    owned = conn.execute(
        """SELECT 1 FROM pre_sessions p JOIN templates t ON p.template_id=t.template_id
           WHERE p.pin_code=? AND t.owner_id=?""", (pre_session_pin, owner_user_id)
    ).fetchone()
    if owned is None:
        raise PermissionError("Q&A source is not owned by the user")


def save_presentation_qa(*, evc_session_id: str, owner_user_id: str, pre_session_pin: str,
                         state: dict[str, Any], expires_at: str | None = None,
                         answer_audio: tuple[int, str, bytes] | None = None,
                         db_path: Path = DB_PATH) -> None:
    ensure_report_schema(db_path)
    with get_conn(db_path) as conn:
        conn.execute("BEGIN IMMEDIATE")
        _check_qa_owner(conn, owner_user_id, pre_session_pin)
        existing = conn.execute("SELECT owner_user_id, pre_session_pin FROM presentation_qa WHERE evc_session_id=?",
                                (evc_session_id,)).fetchone()
        if existing and (existing["owner_user_id"] != owner_user_id or existing["pre_session_pin"] != pre_session_pin):
            raise PermissionError("Q&A session binding differs")
        conn.execute("""INSERT INTO presentation_qa
            (evc_session_id, owner_user_id, pre_session_pin, state_json, expires_at, updated_at)
            VALUES (?, ?, ?, ?, ?, ?) ON CONFLICT(evc_session_id) DO UPDATE SET
            state_json=excluded.state_json, expires_at=excluded.expires_at, updated_at=excluded.updated_at""",
            (evc_session_id, owner_user_id, pre_session_pin, json_dumps(state), expires_at, utc_now()))
        if answer_audio is not None:
            index, question_id, audio = answer_audio
            conn.execute("""INSERT INTO presentation_answer_audio
                            (evc_session_id,owner_user_id,question_index,question_id,audio_wav,expires_at)
                            VALUES(?,?,?,?,?,?) ON CONFLICT(evc_session_id,question_index) DO NOTHING""",
                         (evc_session_id, owner_user_id, index, question_id, audio, expires_at))


def report_answer_audio(user_id: str, session_id: str, index: int | None = None, db_path: Path = DB_PATH):
    ensure_report_schema(db_path)
    with get_conn(db_path) as conn:
        questions = owned_report_questions(conn, user_id, session_id)
        rows = conn.execute("""SELECT question_index,question_id FROM presentation_answer_audio
                              WHERE owner_user_id=? AND odi_session_id=?""", (user_id, session_id)).fetchall()
        available = [row["question_index"] for row in rows if any(
            q["index"] == row["question_index"] and q["key"] == f'id:{row["question_id"]}' for q in questions)]
        if index is None:
            return sorted(available)
        if index not in available:
            raise LookupError("답변 음성을 찾을 수 없습니다.")
        row = conn.execute("SELECT audio_wav FROM presentation_answer_audio WHERE owner_user_id=? AND odi_session_id=? AND question_index=?",
                           (user_id, session_id, index)).fetchone()
        return bytes(row["audio_wav"])


def get_presentation_qa(evc_session_id: str, *, owner_user_id: str, pre_session_pin: str,
                        db_path: Path = DB_PATH) -> dict[str, Any] | None:
    ensure_report_schema(db_path)
    with get_conn(db_path) as conn:
        _check_qa_owner(conn, owner_user_id, pre_session_pin)
        row = conn.execute("SELECT * FROM presentation_qa WHERE evc_session_id=?", (evc_session_id,)).fetchone()
    if row is None:
        return None
    if row["owner_user_id"] != owner_user_id or row["pre_session_pin"] != pre_session_pin:
        raise PermissionError("Q&A session binding differs")
    return json.loads(row["state_json"])


def list_presentation_segments(evc_session_id: str, db_path: Path = DB_PATH) -> list[dict[str, Any]]:
    ensure_report_schema(db_path)
    with get_conn(db_path) as conn:
        rows = conn.execute(
            "SELECT segment_json FROM presentation_segments WHERE evc_session_id = ? ORDER BY step",
            (evc_session_id,),
        ).fetchall()
    return [json.loads(row["segment_json"]) for row in rows]


def list_owned_presentation_segments(
    evc_session_id: str, owner_user_id: str, pre_session_pin: str, db_path: Path = DB_PATH,
) -> list[dict[str, Any]]:
    ensure_report_schema(db_path)
    with get_conn(db_path) as conn:
        rows = conn.execute(
            "SELECT owner_user_id, pre_session_pin, segment_json FROM presentation_segments "
            "WHERE evc_session_id = ? ORDER BY step", (evc_session_id,),
        ).fetchall()
    if any(row["owner_user_id"] != owner_user_id or row["pre_session_pin"] != pre_session_pin for row in rows):
        raise ValueError("presentation segment ownership mismatch")
    return [json.loads(row["segment_json"]) for row in rows]


def upsert_presentation_reaction(
    *,
    evc_session_id: str,
    sequence: int,
    reaction: dict[str, Any],
    owner_user_id: str | None = None,
    pre_session_pin: str | None = None,
    expires_at: str | None = None,
    db_path: Path = DB_PATH,
) -> None:
    ensure_report_schema(db_path)
    with get_conn(db_path) as conn:
        conn.execute(
            """
            INSERT INTO presentation_reactions (
                evc_session_id, sequence, owner_user_id, pre_session_pin, reaction_json, expires_at
            ) VALUES (?, ?, ?, ?, ?, ?)
            ON CONFLICT(evc_session_id, sequence) DO UPDATE SET
                reaction_json = excluded.reaction_json,
                expires_at = excluded.expires_at
            """,
            (
                evc_session_id,
                sequence,
                owner_user_id,
                pre_session_pin,
                json_dumps(reaction),
                expires_at,
            ),
        )


def list_presentation_reactions(
    evc_session_id: str, db_path: Path = DB_PATH
) -> list[dict[str, Any]]:
    ensure_report_schema(db_path)
    with get_conn(db_path) as conn:
        rows = conn.execute(
            "SELECT reaction_json FROM presentation_reactions WHERE evc_session_id = ? ORDER BY sequence",
            (evc_session_id,),
        ).fetchall()
    return [json.loads(row["reaction_json"]) for row in rows]


def get_explicit_evc_binding(pin_code: str, db_path: Path = DB_PATH) -> str | None:
    """Return only the current pre-session's explicit binding, never inferred rows."""
    with get_conn(db_path) as conn:
        row = conn.execute("SELECT evc_session_id FROM pre_sessions WHERE pin_code = ?", (pin_code,)).fetchone()
    return str(row["evc_session_id"]) if row and row["evc_session_id"] else None


def get_evc_session_id_by_pre_session_pin(
    pin_code: str, db_path: Path = DB_PATH
) -> str | None:
    ensure_report_schema(db_path)
    with get_conn(db_path) as conn:
        return _report_binding(conn, pin_code)


def _report_binding(conn: sqlite3.Connection, pin_code: str) -> str | None:
    row = conn.execute(
        "SELECT evc_session_id FROM pre_sessions WHERE pin_code = ?", (pin_code,),
    ).fetchone()
    if not row:
        return None
    if row["evc_session_id"]:
        return str(row["evc_session_id"])
    # PINs can be reused: require owned, unambiguous rows from this PIN's creation window.
    candidates = conn.execute(
        """SELECT s.evc_session_id FROM presentation_segments s
           JOIN pre_sessions p ON p.pin_code = s.pre_session_pin
           JOIN templates t ON t.template_id = p.template_id
           WHERE p.pin_code = ? AND s.owner_user_id = t.owner_id
             AND julianday(s.created_at) >= julianday(p.created_at)
           GROUP BY s.evc_session_id, t.owner_id, p.pin_code, p.created_at
           HAVING NOT EXISTS (
               SELECT 1 FROM presentation_segments other
               WHERE other.evc_session_id = s.evc_session_id
                 AND (other.owner_user_id IS DISTINCT FROM t.owner_id
                   OR other.pre_session_pin IS DISTINCT FROM p.pin_code
                   OR julianday(other.created_at) IS NULL
                   OR julianday(other.created_at) < julianday(p.created_at))
           ) LIMIT 2""", (pin_code,),
    ).fetchall()
    return str(candidates[0]["evc_session_id"]) if len(candidates) == 1 else None


class ReportLeaseError(RuntimeError):
    pass


class ReportSnapshotUnavailableError(ValueError):
    pass


def _require_report_binding(conn, pin_code, user_id, template_id, evc_session_id):
    pre = conn.execute(
        """SELECT p.*, t.owner_id FROM pre_sessions p JOIN templates t ON p.template_id = t.template_id
           WHERE p.pin_code = ?""", (pin_code,),
    ).fetchone()
    if (pre is None or pre["owner_id"] != user_id or pre["template_id"] != template_id
            or evc_session_id is None or _report_binding(conn, pin_code) != evc_session_id):
        raise PermissionError("report session binding differs")
    return pre


def get_linked_report_state(
    *, pin_code: str, owner_user_id: str, template_id: str, evc_session_id: str, db_path: Path = DB_PATH,
) -> dict[str, Any] | None:
    ensure_report_schema(db_path)
    with get_conn(db_path) as conn:
        conn.execute("BEGIN")
        pre = _require_report_binding(conn, pin_code, owner_user_id, template_id, evc_session_id)
        return _linked_report_state(conn, pre, evc_session_id)


def _linked_report_state(conn, pre, evc_session_id):
    if pre["session_id"] is not None:
        saved = conn.execute("SELECT feedback FROM sessions WHERE session_id = ? AND user_id = ?",
                             (pre["session_id"], pre["owner_id"])).fetchone()
        if saved is not None and saved["feedback"] is not None:
            return {"status": "ready", "odi_session_id": pre["session_id"], "feedback": _evaluated_feedback(conn, pre["session_id"], json.loads(saved["feedback"]))}
    lease = conn.execute(
        """SELECT c.lease_until, j.status, j.error_code FROM presentation_report_contexts c
           JOIN presentation_report_jobs j ON j.request_id = c.canonical_request_id WHERE c.evc_session_id = ?""",
        (evc_session_id,),
    ).fetchone()
    if lease is None:
        return None
    if lease["status"] == "generating" and (not lease["lease_until"] or lease["lease_until"] <= utc_now()):
        return {"status": "failed", "error_code": "worker_interrupted"}
    return {"status": lease["status"], "error_code": lease["error_code"]}


def _evaluated_feedback(conn, session_id: str, feedback: dict) -> dict:
    if not isinstance(feedback, dict) or feedback.get("version") != "presentation-report-v2" or not isinstance(feedback.get("generation"), dict):
        return feedback
    from odi.EVC.report_v2.report_schema import report_evaluation
    running = conn.execute(
        "SELECT 1 FROM presentation_report_reassessment_requests WHERE odi_session_id=? AND lease_until>?",
        (session_id, utc_now()),
    ).fetchone() is not None
    feedback["evaluation"] = report_evaluation(feedback, retrying=running).model_dump(mode="json")
    score = feedback.get("score")
    if isinstance(score, dict) and score.get("presenter_percentile") is None and not score.get("presenter_percentile_reason"):
        score["presenter_percentile_reason"] = "insufficient_comparison_data"
    qa = feedback.get("qa_feedback")
    if isinstance(qa, dict) and qa.get("answer_speed_score") is None and not qa.get("answer_speed_reason"):
        qa["answer_speed_reason"] = "criteria_not_configured"
    if isinstance(qa, dict) and any(not q.get("source_steps") for q in qa.get("questions", [])):
        source = conn.execute("""SELECT q.state_json FROM presentation_qa q
            JOIN presentation_reports r ON r.evc_session_id=q.evc_session_id
            JOIN sessions s ON s.session_id=r.odi_session_id AND s.user_id=q.owner_user_id
            WHERE s.session_id=? AND (q.expires_at IS NULL OR julianday(q.expires_at)>julianday('now'))""",
            (session_id,),
        ).fetchone()
        if source:
            answers = json.loads(source["state_json"]).get("answers", {})
            for question in qa.get("questions", []):
                stored = answers.get(str(question.get("question_index")), {})
                if (not question.get("source_steps") and stored.get("source_steps") and
                    stored.get("question") == question.get("question") and
                    stored.get("question_id") == question.get("question_id") and
                    stored.get("transcript") == question.get("answer")):
                    question["source_steps"] = stored["source_steps"]
    return feedback


def claim_report_reassessment(*, pin_code: str, owner_user_id: str, template_id: str,
                              evc_session_id: str, request_id: str, lease_seconds: int,
                              db_path: Path = DB_PATH) -> dict:
    ensure_report_schema(db_path)
    with get_conn(db_path) as conn:
        conn.execute("BEGIN IMMEDIATE")
        pre = _require_report_binding(conn, pin_code, owner_user_id, template_id, evc_session_id)
        state = _linked_report_state(conn, pre, evc_session_id)
        if not state or state["status"] != "ready":
            raise ValueError("report is not available")
        session_id = state["odi_session_id"]
        request = conn.execute("SELECT * FROM presentation_report_reassessment_requests WHERE request_id=?", (request_id,)).fetchone()
        if request and request["odi_session_id"] != session_id:
            raise ValueError("request_id belongs to another session")
        if request and request["finished_at"] is not None:
            return state
        now = utc_now()
        active = conn.execute("SELECT 1 FROM presentation_report_reassessment_requests WHERE odi_session_id=? AND lease_until>?",
                              (session_id, now)).fetchone()
        if active:
            raise ReportLeaseError("report reassessment is already running")
        if not state["feedback"].get("evaluation", {}).get("retryable"):
            return state
        conn.execute("UPDATE presentation_report_reassessment_requests SET lease_token=NULL, lease_until=NULL, finished_at=? "
                     "WHERE odi_session_id=? AND request_id<>? AND finished_at IS NULL", (now, session_id, request_id))
        lease = uuid4().hex
        until = (datetime.now(timezone.utc) + timedelta(seconds=lease_seconds)).isoformat(timespec="seconds").replace("+00:00", "Z")
        conn.execute("INSERT INTO presentation_report_reassessment_requests(request_id,odi_session_id,lease_token,lease_until) "
                     "VALUES(?,?,?,?) ON CONFLICT(request_id) DO UPDATE SET lease_token=excluded.lease_token, lease_until=excluded.lease_until",
                     (request_id, session_id, lease, until))
        return {**state, "lease_token": lease}


def finish_report_reassessment(*, pin_code: str, owner_user_id: str, template_id: str, evc_session_id: str,
                               request_id: str, lease_token: str, feedback: dict | None,
                               db_path: Path = DB_PATH) -> dict:
    ensure_report_schema(db_path)
    with get_conn(db_path) as conn:
        conn.execute("BEGIN IMMEDIATE")
        pre = _require_report_binding(conn, pin_code, owner_user_id, template_id, evc_session_id)
        session_id = pre["session_id"]
        now = utc_now()
        claim = conn.execute("UPDATE presentation_report_reassessment_requests SET finished_at=?, lease_token=NULL, lease_until=NULL "
                             "WHERE request_id=? AND odi_session_id=? AND lease_token=? AND lease_until>?",
                             (now, request_id, session_id, lease_token, now))
        if claim.rowcount != 1:
            raise ReportLeaseError("report reassessment lease expired")
        if feedback is not None:
            current = conn.execute("SELECT feedback FROM sessions WHERE session_id=? AND user_id=?",
                                   (session_id, owner_user_id)).fetchone()
            if not current:
                raise ValueError("report no longer exists")
            saved = json.loads(current["feedback"])
            # Media and any independent fields may have been updated during reassessment.
            saved.update(feedback)
            encoded = json_dumps(saved)
            conn.execute("UPDATE sessions SET feedback=? WHERE session_id=? AND user_id=?", (encoded, session_id, owner_user_id))
            conn.execute("UPDATE presentation_reports SET feedback_json=?, generator=? WHERE evc_session_id=? AND odi_session_id=?",
                         (encoded, saved["generation"]["generator"], evc_session_id, session_id))
        return _linked_report_state(conn, pre, evc_session_id)


def claim_report_context(
    *, pin_code: str, owner_user_id: str, template_id: str, evc_session_id: str, request_id: str,
    lease_seconds: int, snapshot: dict[str, Any] | None = None, policy_version: str = "",
    provider_setup_id: str = "", db_path: Path = DB_PATH,
) -> dict[str, Any] | None:
    """Claim or resume the single report for this binding. None means no snapshot was supplied or stored."""
    ensure_report_schema(db_path)
    # Serialization does not hold the SQLite write lock.
    encoded = json_dumps(snapshot) if snapshot is not None else None
    with get_conn(db_path) as conn:
        conn.execute("BEGIN IMMEDIATE")
        pre = _require_report_binding(conn, pin_code, owner_user_id, template_id, evc_session_id)
        state = _linked_report_state(conn, pre, evc_session_id)
        if state and state["status"] == "ready":
            return state
        if pre["state"] != "running" or pre["session_id"] is not None:
            raise ValueError("pre-session is not reportable")
        if state and state["status"] == "generating":
            raise ReportLeaseError("report is already being generated")
        claimed = conn.execute("SELECT * FROM presentation_report_contexts WHERE evc_session_id = ?",
                               (evc_session_id,)).fetchone()
        if claimed is None and encoded is None:
            return None
        if claimed and claimed["owner_user_id"] != owner_user_id:
            raise PermissionError("report snapshot ownership changed")
        if claimed and claimed["expires_at"] <= utc_now():
            raise ReportSnapshotUnavailableError("report source snapshot has expired")
        request = conn.execute("SELECT evc_session_id FROM presentation_report_jobs WHERE request_id = ?",
                               (request_id,)).fetchone()
        if request and request["evc_session_id"] != evc_session_id:
            raise ValueError("request_id belongs to another session")
        now = utc_now()
        token = uuid4().hex
        until = (datetime.now(timezone.utc) + timedelta(seconds=lease_seconds)).isoformat(timespec="seconds").replace("+00:00", "Z")
        canonical = claimed["canonical_request_id"] if claimed else request_id
        conn.execute(
            """INSERT INTO presentation_report_jobs
               (job_id, evc_session_id, request_id, status, attempt_count, started_at)
               VALUES (?, ?, ?, 'generating', 1, ?)
               ON CONFLICT(request_id) DO UPDATE SET status = 'generating',
                 attempt_count = attempt_count + 1, started_at = excluded.started_at, finished_at = NULL, error_code = NULL""",
            (make_id("report_job"), evc_session_id, canonical, now),
        )
        if claimed is None:
            conn.execute(
                """INSERT INTO presentation_report_contexts (evc_session_id, owner_user_id, canonical_request_id,
                   snapshot_hash, snapshot_json, policy_version, provider_setup_id, lease_token, lease_until, expires_at)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (evc_session_id, owner_user_id, canonical, hashlib.sha256(encoded.encode("utf-8")).hexdigest(),
                 encoded, policy_version, provider_setup_id, token, until, utc_after_minutes(24 * 60)),
            )
            # Old PIN rows can be resolved from a unique defensive ownership match.
            if pre["evc_session_id"] is None:
                conn.execute("UPDATE pre_sessions SET evc_session_id = ? WHERE pin_code = ?", (evc_session_id, pin_code))
        else:
            encoded = claimed["snapshot_json"]
            if encoded is None or hashlib.sha256(encoded.encode("utf-8")).hexdigest() != claimed["snapshot_hash"]:
                raise ReportSnapshotUnavailableError("stored report snapshot is unavailable or invalid")
            conn.execute("UPDATE presentation_report_contexts SET lease_token = ?, lease_until = ? WHERE evc_session_id = ?",
                         (token, until, evc_session_id))
    return {"status": "generating", "request_id": canonical, "lease_token": token, "snapshot": json.loads(encoded)}


def fail_report_context(
    *, evc_session_id: str, lease_token: str, error_code: str, db_path: Path = DB_PATH,
) -> bool:
    ensure_report_schema(db_path)
    with get_conn(db_path) as conn:
        conn.execute("BEGIN IMMEDIATE")
        cur = conn.execute(
            """UPDATE presentation_report_jobs SET status = 'failed', error_code = ?, finished_at = ?
               WHERE status = 'generating' AND request_id IN (
                 SELECT canonical_request_id FROM presentation_report_contexts
                 WHERE evc_session_id = ? AND lease_token = ? AND lease_until > ?)""",
            (error_code, utc_now(), evc_session_id, lease_token, utc_now()),
        )
        if cur.rowcount:
            conn.execute("UPDATE presentation_report_contexts SET lease_token = NULL, lease_until = NULL WHERE evc_session_id = ?",
                         (evc_session_id,))
        return bool(cur.rowcount)


def start_report_job(
    *, evc_session_id: str, request_id: str, db_path: Path = DB_PATH
) -> dict[str, Any]:
    ensure_report_schema(db_path)
    with get_conn(db_path) as conn:
        conn.execute("BEGIN IMMEDIATE")
        existing = conn.execute(
            "SELECT * FROM presentation_report_jobs WHERE request_id = ?", (request_id,)
        ).fetchone()
        if existing is None:
            job_id = make_id("report_job")
            conn.execute(
                """
                INSERT INTO presentation_report_jobs (
                    job_id, evc_session_id, request_id, status, attempt_count, started_at
                ) VALUES (?, ?, ?, 'generating', 1, ?)
                """,
                (job_id, evc_session_id, request_id, utc_now()),
            )
        else:
            job_id = existing["job_id"]
            if existing["evc_session_id"] != evc_session_id:
                raise ValueError("request_id belongs to another session")
            if existing["status"] == "failed":
                conn.execute(
                    """
                    UPDATE presentation_report_jobs SET status = 'generating',
                        attempt_count = attempt_count + 1, error_code = NULL, started_at = ?
                    WHERE job_id = ?
                    """,
                    (utc_now(), job_id),
                )
    return get_report_job(request_id=request_id, db_path=db_path) or {}


def fail_report_job(request_id: str, error_code: str, db_path: Path = DB_PATH) -> None:
    ensure_report_schema(db_path)
    with get_conn(db_path) as conn:
        conn.execute(
            """
            UPDATE presentation_report_jobs
            SET status = 'failed', error_code = ?, finished_at = ?
            WHERE request_id = ? AND status != 'ready'
            """,
            (error_code, utc_now(), request_id),
        )


def get_report_job(request_id: str, db_path: Path = DB_PATH) -> dict[str, Any] | None:
    ensure_report_schema(db_path)
    with get_conn(db_path) as conn:
        row = conn.execute(
            "SELECT * FROM presentation_report_jobs WHERE request_id = ?", (request_id,)
        ).fetchone()
    return dict(row) if row else None


def get_presentation_report(evc_session_id: str, db_path: Path = DB_PATH) -> dict[str, Any] | None:
    ensure_report_schema(db_path)
    with get_conn(db_path) as conn:
        row = conn.execute(
            "SELECT * FROM presentation_reports WHERE evc_session_id = ?", (evc_session_id,)
        ).fetchone()
    if row is None:
        return None
    result = dict(row)
    result["feedback"] = json.loads(result.pop("feedback_json"))
    return result


def get_presentation_transcript_for_session(
    session_id: str, user_id: str, db_path: Path = DB_PATH
) -> list[dict[str, Any]]:
    ensure_report_schema(db_path)
    with get_conn(db_path) as conn:
        owned = conn.execute(
            "SELECT 1 FROM sessions WHERE session_id = ? AND user_id = ?",
            (session_id, user_id),
        ).fetchone()
        if owned is None:
            raise ValueError("session does not exist or is not owned by the user")
        report = conn.execute(
            "SELECT evc_session_id FROM presentation_reports WHERE odi_session_id = ?",
            (session_id,),
        ).fetchone()
    if report is None:
        return []
    return list_presentation_segments(str(report["evc_session_id"]), db_path=db_path)


def delete_presentation_source_data(
    session_id: str, user_id: str, db_path: Path = DB_PATH
) -> int:
    ensure_report_schema(db_path)
    with get_conn(db_path) as conn:
        owned = conn.execute(
            "SELECT 1 FROM sessions WHERE session_id = ? AND user_id = ?",
            (session_id, user_id),
        ).fetchone()
        if owned is None:
            raise ValueError("session does not exist or is not owned by the user")
        report = conn.execute(
            "SELECT evc_session_id FROM presentation_reports WHERE odi_session_id = ?",
            (session_id,),
        ).fetchone()
        if report is None:
            return 0
        evc_session_id = str(report["evc_session_id"])
        deleted_segments = conn.execute(
            "DELETE FROM presentation_segments WHERE evc_session_id = ?", (evc_session_id,)
        ).rowcount
        conn.execute("DELETE FROM presentation_audio_recoveries WHERE evc_session_id = ?", (evc_session_id,))
        deleted_reactions = conn.execute(
            "DELETE FROM presentation_reactions WHERE evc_session_id = ?", (evc_session_id,)
        ).rowcount
        deleted_qa = conn.execute("DELETE FROM presentation_qa WHERE evc_session_id=?", (evc_session_id,)).rowcount
        conn.execute("DELETE FROM presentation_answer_audio WHERE evc_session_id=? AND owner_user_id=?", (evc_session_id, user_id))
    return deleted_segments + deleted_reactions + deleted_qa


def get_report_job_by_pre_session_pin(
    pin_code: str, db_path: Path = DB_PATH
) -> dict[str, Any] | None:
    ensure_report_schema(db_path)
    evc_session_id = get_evc_session_id_by_pre_session_pin(pin_code, db_path=db_path)
    if not evc_session_id:
        return None
    with get_conn(db_path) as conn:
        row = conn.execute(
            """
            SELECT j.* FROM presentation_report_jobs j
            WHERE j.evc_session_id = ?
            ORDER BY (j.request_id = (SELECT c.canonical_request_id FROM presentation_report_contexts c
                       WHERE c.evc_session_id = j.evc_session_id)) DESC, j.created_at DESC LIMIT 1
            """,
            (evc_session_id,),
        ).fetchone()
    return dict(row) if row else None


def recover_stale_report_jobs(stale_minutes: int = 10, db_path: Path = DB_PATH) -> int:
    ensure_report_schema(db_path)
    with get_conn(db_path) as conn:
        conn.execute("BEGIN IMMEDIATE")
        cur = conn.execute(
            """
            UPDATE presentation_report_jobs
            SET status = 'queued', error_code = 'worker_interrupted'
            WHERE status = 'generating' AND (
              request_id IN (SELECT canonical_request_id FROM presentation_report_contexts WHERE lease_until <= ?)
              OR (julianday(started_at) <= julianday('now', ?)
                  AND request_id NOT IN (SELECT canonical_request_id FROM presentation_report_contexts))
            )
            """,
            (utc_now(), f"-{max(1, stale_minutes)} minutes"),
        )
        conn.execute("UPDATE presentation_report_contexts SET lease_token = NULL, lease_until = NULL WHERE lease_until <= ?",
                     (utc_now(),))
        _expire_report_contexts(conn, utc_now())
    return cur.rowcount


def _expire_report_contexts(conn: sqlite3.Connection, now: str) -> None:
    conn.execute(
        """UPDATE presentation_report_jobs SET status = 'failed', error_code = 'snapshot_expired', finished_at = ?
           WHERE status != 'ready' AND request_id IN (
             SELECT canonical_request_id FROM presentation_report_contexts
             WHERE snapshot_json IS NOT NULL AND expires_at <= ? AND (lease_until IS NULL OR lease_until <= ?))""",
        (now, now, now),
    )
    conn.execute(
        """UPDATE presentation_report_contexts SET snapshot_json = NULL, lease_token = NULL, lease_until = NULL
           WHERE expires_at <= ? AND (lease_until IS NULL OR lease_until <= ?)""", (now, now),
    )
    conn.execute(
        """DELETE FROM presentation_report_contexts WHERE expires_at <= ? AND (run_summary_json IS NOT NULL OR
           evc_session_id NOT IN (SELECT evc_session_id FROM pre_sessions WHERE evc_session_id IS NOT NULL))""", (now,),
    )


def delete_expired_presentation_data(db_path: Path = DB_PATH) -> dict[str, int]:
    ensure_report_schema(db_path)
    now = utc_now()
    with get_conn(db_path) as conn:
        segment_count = conn.execute(
            "DELETE FROM presentation_segments WHERE expires_at IS NOT NULL AND expires_at <= ?", (now,)
        ).rowcount
        conn.execute("DELETE FROM presentation_audio_recoveries WHERE expires_at <= ?", (now,))
        reaction_count = conn.execute(
            "DELETE FROM presentation_reactions WHERE expires_at IS NOT NULL AND expires_at <= ?", (now,)
        ).rowcount
        report_count = conn.execute(
            "DELETE FROM presentation_reports WHERE expires_at IS NOT NULL AND expires_at <= ?", (now,)
        ).rowcount
        conn.execute("DELETE FROM presentation_qa WHERE expires_at IS NOT NULL AND expires_at <= ?", (now,))
        conn.execute("DELETE FROM presentation_answer_audio WHERE odi_session_id IS NULL AND expires_at IS NOT NULL AND expires_at <= ?", (now,))
        _expire_report_contexts(conn, now)
    return {"segments": segment_count, "reactions": reaction_count, "reports": report_count}


def attach_session_to_pre_session(
    pin_code: str,
    session_id: str,
    state: str = "finished",
    db_path: Path = DB_PATH,
) -> None:
    with get_conn(db_path) as conn:
        cur = conn.execute(
            """
            UPDATE pre_sessions
            SET session_id = ?,
                state = ?
            WHERE pin_code = ?
            """,
            (session_id, state, pin_code),
        )

        if cur.rowcount == 0:
            raise ValueError(f"존재하지 않는 pin_code입니다: {pin_code}")


def delete_expired_pre_sessions(db_path: Path = DB_PATH) -> int:
    ensure_report_schema(db_path)
    with get_conn(db_path) as conn:
        cur = conn.execute(
            """
            DELETE FROM pre_sessions
            WHERE expires_at <= ? AND state IN ('waiting','expired','cancelled')
              AND session_id IS NULL AND evc_session_id IS NULL
            """,
            (utc_now(),),
        )
        _expire_report_contexts(conn, utc_now())

    return cur.rowcount


def start_session_from_template(
    user_id: str,
    template_id: str,
    db_path: Path = DB_PATH,
) -> str:
    session_id = make_id("session")

    with get_conn(db_path) as conn:
        template_row = conn.execute(
            """
            SELECT template
            FROM templates
            WHERE template_id = ?
            """,
            (template_id,),
        ).fetchone()

        if template_row is None:
            raise ValueError(f"존재하지 않는 template_id입니다: {template_id}")

        conn.execute(
            """
            INSERT INTO sessions (
                session_id,
                user_id,
                template_id,
                template,
                feedback,
                state,
                started_at
            )
            VALUES (?, ?, ?, ?, NULL, 'running', ?)
            """,
            (
                session_id,
                user_id,
                template_id,
                template_row["template"],
                utc_now(),
            ),
        )

    return session_id


def create_session_with_snapshot(
    user_id: str,
    template: dict[str, Any],
    feedback: dict[str, Any] | None = None,
    template_id: str | None = None,
    state: str = "completed",
    db_path: Path = DB_PATH,
) -> str:
    session_id = make_id("session")
    now = utc_now()
    if feedback is not None:
        feedback = bind_feedback_media(feedback, session_id)

    with get_conn(db_path) as conn:
        conn.execute(
            """
            INSERT INTO sessions (
                session_id,
                user_id,
                template_id,
                template,
                feedback,
                state,
                started_at,
                ended_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                session_id,
                user_id,
                template_id,
                json_dumps(template),
                json_dumps(feedback) if feedback is not None else None,
                state,
                now,
                now if state == "completed" else None,
            ),
        )

    return session_id


def finish_session(
    session_id: str,
    feedback: dict[str, Any],
    db_path: Path = DB_PATH,
) -> None:
    feedback = bind_feedback_media(feedback, session_id)
    with get_conn(db_path) as conn:
        cur = conn.execute(
            """
            UPDATE sessions
            SET feedback = ?,
                state = 'completed',
                ended_at = ?
            WHERE session_id = ?
            """,
            (json_dumps(feedback), utc_now(), session_id),
        )

        if cur.rowcount == 0:
            raise ValueError(f"존재하지 않는 session_id입니다: {session_id}")


def update_session_media(
    session_id: str,
    user_id: str,
    media: dict[str, Any],
    db_path: Path = DB_PATH,
) -> None:
    """Attach playback media to one completed/running session without replacing its report."""
    with get_conn(db_path) as conn:
        row = conn.execute(
            "SELECT user_id, feedback FROM sessions WHERE session_id = ?",
            (session_id,),
        ).fetchone()
        if row is None or str(row["user_id"]) != str(user_id):
            raise ValueError("영상 연결 대상 세션이 없거나 접근 권한이 없습니다.")

        feedback = json_loads_or_none(row["feedback"])
        if not isinstance(feedback, dict):
            feedback = {}

        existing_media = feedback.get("media")
        merged_media = dict(existing_media) if isinstance(existing_media, dict) else {}
        # session_id/version은 클라이언트 입력을 신뢰하지 않고 서버가 확정합니다.
        merged_media.update(media)
        feedback["media"] = merged_media
        feedback = bind_feedback_media(feedback, session_id)

        conn.execute(
            "UPDATE sessions SET feedback = ? WHERE session_id = ?",
            (json_dumps(feedback), session_id),
        )


def get_session(session_id: str, db_path: Path = DB_PATH) -> dict[str, Any] | None:
    ensure_report_schema(db_path)
    with get_conn(db_path) as conn:
        row = conn.execute(
            """
            SELECT session_id, user_id, template_id, template, feedback, state, started_at, ended_at, created_at, updated_at
            FROM sessions
            WHERE session_id = ?
            """,
            (session_id,),
        ).fetchone()

        if row is None:
            return None
        feedback = _evaluated_feedback(conn, session_id, json_loads_or_none(row["feedback"]))
        if isinstance(feedback, dict) and isinstance(feedback.get("score"), dict):
            percentile = presenter_percentile(conn, session_id)
            if percentile is not None:
                feedback["score"]["presenter_percentile"] = percentile
                feedback["score"]["presenter_percentile_reason"] = None
        pre = conn.execute("SELECT pin_code FROM pre_sessions WHERE session_id=?", (session_id,)).fetchone()

    return {
        "session_id": row["session_id"],
        "user_id": row["user_id"],
        "template_id": row["template_id"],
        "template": json.loads(row["template"]),
        "feedback": feedback,
        "report_retry_pin": pre["pin_code"] if pre and isinstance(feedback, dict) and feedback.get("evaluation") else None,
        "state": row["state"],
        "started_at": row["started_at"],
        "ended_at": row["ended_at"],
        "created_at": row["created_at"],
        "updated_at": row["updated_at"],
    }


def presenter_percentile(conn, session_id: str) -> int | None:
    from math import ceil
    eligible = """SELECT s.session_id, s.user_id, s.ended_at, s.created_at,
                       json_extract(s.template,'$.type') AS presentation_type,
                       COALESCE(json_extract(s.feedback,'$.generation.language'), (
                           SELECT CASE WHEN COUNT(*) > 0
                               AND COUNT(json_extract(seg.segment_json,'$.context.language'))=COUNT(*)
                               AND COUNT(DISTINCT json_extract(seg.segment_json,'$.context.language'))=1
                               THEN MIN(json_extract(seg.segment_json,'$.context.language')) END
                           FROM presentation_segments seg
                           WHERE seg.evc_session_id=r.evc_session_id AND seg.owner_user_id=s.user_id
                       )) AS language,
                       json_extract(s.feedback,'$.generation.stt_provider') AS stt_provider,
                       json_extract(s.feedback,'$.version') AS report_version,
                       json_extract(s.feedback,'$.score.overall_score') AS score,
                       c.policy_version, c.provider_setup_id
                FROM sessions s JOIN presentation_reports r ON r.odi_session_id=s.session_id
                JOIN presentation_report_contexts c ON c.evc_session_id=r.evc_session_id AND c.owner_user_id=s.user_id
                WHERE s.state='completed' AND json_extract(s.feedback,'$.evaluation.status')='complete'"""
    subject = conn.execute(eligible + " AND s.session_id=?", (session_id,)).fetchone()
    if subject is None:
        return None
    conditions = ("presentation_type", "language", "stt_provider", "report_version", "policy_version", "provider_setup_id")
    subject_score = _parse_int_score(subject["score"])
    if any(not subject[key] for key in conditions) or subject_score is None or not 0 <= subject_score <= 100:
        return None
    rows = conn.execute(f"""WITH eligible AS ({eligible})
                SELECT user_id, score FROM eligible WHERE {' AND '.join(f'{key}=?' for key in conditions)}
                ORDER BY julianday(COALESCE(ended_at,created_at)) DESC, session_id DESC""",
                tuple(subject[key] for key in conditions)).fetchall()
    latest = {subject["user_id"]: subject_score}
    for row in rows:
        row_score = _parse_int_score(row["score"])
        if row_score is not None and 0 <= row_score <= 100:
            latest.setdefault(row["user_id"], row_score)
    if len(latest) < 30:
        return None
    higher = sum(score > subject_score for score in latest.values())
    tied = sum(score == subject_score for score in latest.values())
    return ceil((higher + (tied + 1) / 2) * 100 / len(latest))


def get_user_report_comparison(
    user_id: str,
    current_session_id: str | None = None,
    db_path: Path = DB_PATH,
) -> dict[str, Any]:
    """Build mutable account comparison data without copying it into feedback JSON."""
    with get_conn(db_path) as conn:
        rows = conn.execute(
            """
            SELECT session_id, feedback, created_at
            FROM sessions
            WHERE user_id = ? AND state = 'completed' AND feedback IS NOT NULL
            ORDER BY created_at DESC, session_id DESC
            """,
            (user_id,),
        ).fetchall()

    scored: list[dict[str, Any]] = []
    for row in rows:
        feedback = json_loads_or_none(row["feedback"])
        if not isinstance(feedback, dict):
            continue
        score = feedback.get("score") or {}
        scores = (feedback.get("score_card") or {}).get("scores") or {}
        try:
            scored.append({
                "session_id": str(row["session_id"]),
                "overall_score": int(score["overall_score"]),
                "engagement": int(scores["engagement"]),
                "clarity": int(scores["clarity"]),
                "credibility": int(scores["credibility"]),
            })
        except (KeyError, TypeError, ValueError):
            continue

    account_average = None
    if scored:
        count = len(scored)
        account_average = {
            "overall_score": round(sum(item["overall_score"] for item in scored) / count),
            "engagement": round(sum(item["engagement"] for item in scored) / count),
            "clarity": round(sum(item["clarity"] for item in scored) / count),
            "credibility": round(sum(item["credibility"] for item in scored) / count),
            "session_count": count,
        }

    previous_session = None
    if current_session_id:
        current_index = next(
            (index for index, item in enumerate(scored) if item["session_id"] == current_session_id),
            None,
        )
        if current_index is not None and current_index + 1 < len(scored):
            current = scored[current_index]
            previous = scored[current_index + 1]
            previous_session = {
                "session_id": previous["session_id"],
                "overall_score": previous["overall_score"],
                "score_delta": current["overall_score"] - previous["overall_score"],
            }

    return {
        "account_average": account_average,
        "previous_session": previous_session,
    }


def get_latest_completed_session_by_template_id(
    template_id: str,
    db_path: Path = DB_PATH,
    *,
    user_id: str | None = None,
) -> dict[str, Any] | None:
    """Find the latest completed report for a template, optionally scoped to its user."""
    with get_conn(db_path) as conn:
        if user_id is None:
            row = conn.execute(
                """
                SELECT session_id, user_id, template_id, template, feedback, state, started_at, ended_at, created_at, updated_at
                FROM sessions
                WHERE template_id = ? AND state = 'completed' AND feedback IS NOT NULL
                ORDER BY created_at DESC, session_id DESC
                LIMIT 1
                """,
                (template_id,),
            ).fetchone()
        else:
            row = conn.execute(
                """
                SELECT session_id, user_id, template_id, template, feedback, state, started_at, ended_at, created_at, updated_at
                FROM sessions
                WHERE template_id = ? AND state = 'completed' AND feedback IS NOT NULL
                  AND user_id = ?
                ORDER BY created_at DESC, session_id DESC
                LIMIT 1
                """,
                (template_id, user_id),
            ).fetchone()

    if row is None:
        return None

    return {
        "session_id": row["session_id"],
        "user_id": row["user_id"],
        "template_id": row["template_id"],
        "template": json.loads(row["template"]),
        "feedback": json_loads_or_none(row["feedback"]),
        "state": row["state"],
        "started_at": row["started_at"],
        "ended_at": row["ended_at"],
        "created_at": row["created_at"],
        "updated_at": row["updated_at"],
    }


def list_sessions_by_user(
    user_id: str,
    limit: int = 20,
    db_path: Path = DB_PATH,
    offset: int = 0,
) -> list[dict[str, Any]]:
    with get_conn(db_path) as conn:
        rows = conn.execute(
            """
            SELECT session_id, user_id, template_id, template, feedback, state, started_at, ended_at, created_at, updated_at
            FROM sessions
            WHERE user_id = ?
            ORDER BY created_at DESC, session_id DESC
            LIMIT ? OFFSET ?
            """,
            (user_id, limit, offset),
        ).fetchall()

    return [
        {
            "session_id": row["session_id"],
            "user_id": row["user_id"],
            "template_id": row["template_id"],
            "template": json.loads(row["template"]),
            "feedback": json_loads_or_none(row["feedback"]),
            "state": row["state"],
            "started_at": row["started_at"],
            "ended_at": row["ended_at"],
            "created_at": row["created_at"],
            "updated_at": row["updated_at"],
        }
        for row in rows
    ]


def delete_session(session_id: str, user_id: str | None = None, db_path: Path = DB_PATH) -> None:
    ensure_report_schema(db_path)
    with get_conn(db_path) as conn:
        owner_filter = "" if user_id is None else " AND user_id = ?"
        params = (session_id,) if user_id is None else (session_id, user_id)
        owned = conn.execute(
            f"SELECT session_id FROM sessions WHERE session_id = ?{owner_filter}", params
        ).fetchone()
        if owned is None:
            raise ValueError("삭제할 세션이 없거나 접근 권한이 없습니다.")
        evc_rows = conn.execute(
            "SELECT evc_session_id FROM presentation_reports WHERE odi_session_id = ?",
            (session_id,),
        ).fetchall()
        for row in evc_rows:
            evc_session_id = row["evc_session_id"]
            conn.execute("DELETE FROM presentation_segments WHERE evc_session_id = ?", (evc_session_id,))
            conn.execute("DELETE FROM presentation_audio_recoveries WHERE evc_session_id = ?", (evc_session_id,))
            conn.execute("DELETE FROM presentation_qa WHERE evc_session_id = ?", (evc_session_id,))
            conn.execute("DELETE FROM presentation_reactions WHERE evc_session_id = ?", (evc_session_id,))
            conn.execute("DELETE FROM presentation_report_jobs WHERE evc_session_id = ?", (evc_session_id,))
            conn.execute("DELETE FROM presentation_reports WHERE evc_session_id = ?", (evc_session_id,))
        conn.execute("DELETE FROM sessions WHERE session_id = ?", (session_id,))


def delete_expired_unlinked_templates(
    owner_id: str,
    favorite_template_ids: list[str],
    max_age_minutes: int = 60,
    db_path: Path = DB_PATH,
) -> list[str]:
    """Compatibility endpoint: reusable environments persist until explicitly deleted."""
    return []
