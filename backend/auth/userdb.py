from contextlib import contextmanager
from datetime import datetime, timezone
import hmac
import secrets
import sqlite3
from pathlib import Path

from odi.db import pg_adapter
from . import sushihash

BASE_DIR = Path(__file__).resolve().parent
DEFAULT_DB_PATH = (BASE_DIR.parent / "DB" / "sushiusers.db").resolve()
DB_PATH = DEFAULT_DB_PATH
POSTGRES_SCHEMA_PATH = BASE_DIR / "postgres_schema.sql"


def _postgres_dsn() -> str | None:
    return pg_adapter.resolve_postgres_dsn(DB_PATH, DEFAULT_DB_PATH)


def is_postgres_mode() -> bool:
    return _postgres_dsn() is not None


@contextmanager
def get_connection():
    pg_dsn = _postgres_dsn()
    if pg_dsn is not None:
        with pg_adapter.PgConnection(pg_dsn, search_path="auth") as conn:
            yield conn
        return
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    try:
        yield conn
    finally:
        conn.close()


def init_auth_db() -> None:
    pg_dsn = _postgres_dsn()
    if pg_dsn is not None:
        schema_sql = POSTGRES_SCHEMA_PATH.read_text(encoding="utf-8")
        with pg_adapter.PgConnection(pg_dsn) as conn:
            conn.executescript(schema_sql)
        return
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    with get_connection() as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS users (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL,
                email TEXT NOT NULL UNIQUE,
                password_hash TEXT NOT NULL,
                email_verified INTEGER NOT NULL DEFAULT 0,
                created_at TEXT DEFAULT CURRENT_TIMESTAMP
            )
            """
        )
        _ensure_pending_registration(conn)
        _ensure_google_tables(conn)
        _ensure_apple_identities(conn)
        _ensure_password_reset_table(conn)
        _ensure_account_verification_table(conn)
        conn.commit()


def get_user(email=None, user_id=None):
    if email is None and user_id is None:
        return None

    with get_connection() as conn:
        if user_id is not None:
            return conn.execute(
                "SELECT * FROM users WHERE id = ?",
                (user_id,),
            ).fetchone()
        return conn.execute(
            "SELECT * FROM users WHERE LOWER(email) = LOWER(?)",
            (email,),
        ).fetchone()


def create_user(email, password_hash, name, created_at, email_verified=0):
    with get_connection() as conn:
        conn.execute(
            "INSERT INTO users (email, password_hash, name, created_at, email_verified) VALUES (?, ?, ?, ?, ?)",
            (email, password_hash, name, str(created_at), email_verified),
        )
        conn.commit()


def edit_user(id, email, password_hash, name, email_verified=0):
    with get_connection() as conn:
        previous = conn.execute("SELECT email FROM users WHERE id = ?", (id,)).fetchone()
        conn.execute(
            "UPDATE users SET email = ?, password_hash = ?, name = ?, email_verified = ? WHERE id = ?",
            (email, password_hash, name, email_verified, id),
        )
        if previous and previous["email"] != email:
            _ensure_account_verification_table(conn)
            conn.execute("DELETE FROM account_email_verifications WHERE user_id = ?", (id,))
        conn.commit()


def update_password(user_id, password_hash):
    """Update only a password so account profile and verification state are preserved."""
    with get_connection() as conn:
        conn.execute(
            "UPDATE users SET password_hash = ? WHERE id = ?",
            (password_hash, user_id),
        )
        conn.commit()


def _ensure_password_reset_table(conn):
    if is_postgres_mode():
        return
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS password_reset_tokens (
            email TEXT PRIMARY KEY,
            code TEXT NOT NULL,
            created_at INTEGER NOT NULL
        )
        """
    )


def save_password_reset_code(email, code, created_at):
    with get_connection() as conn:
        _ensure_password_reset_table(conn)
        conn.execute(
            """
            INSERT INTO password_reset_tokens (email, code, created_at)
            VALUES (?, ?, ?)
            ON CONFLICT(email) DO UPDATE SET code = excluded.code, created_at = excluded.created_at
            """,
            (email, code, created_at),
        )
        conn.commit()


def get_password_reset_code(email):
    with get_connection() as conn:
        _ensure_password_reset_table(conn)
        return conn.execute(
            "SELECT * FROM password_reset_tokens WHERE email = ?",
            (email,),
        ).fetchone()


def delete_password_reset_code(email):
    with get_connection() as conn:
        _ensure_password_reset_table(conn)
        conn.execute("DELETE FROM password_reset_tokens WHERE email = ?", (email,))
        conn.commit()


def delete_user(id):
    with get_connection() as conn:
        _ensure_google_tables(conn)
        _ensure_apple_identities(conn)
        _ensure_account_verification_table(conn)
        conn.execute("DELETE FROM google_identities WHERE user_id = ?", (id,))
        conn.execute("DELETE FROM apple_identities WHERE user_id = ?", (id,))
        conn.execute("DELETE FROM account_email_verifications WHERE user_id = ?", (id,))
        conn.execute("DELETE FROM account_email_send_limits WHERE user_id = ?", (id,))
        conn.execute("DELETE FROM users WHERE id = ?", (id,))
        conn.commit()


def _ensure_google_tables(conn):
    if is_postgres_mode():
        return
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS google_identities (
            subject TEXT PRIMARY KEY,
            user_id INTEGER NOT NULL UNIQUE
        )
        """
    )
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS google_oauth_states (
            state TEXT PRIMARY KEY,
            verifier TEXT NOT NULL,
            browser_hash TEXT NOT NULL,
            redirect_uri TEXT NOT NULL,
            return_to TEXT NOT NULL,
            expires INTEGER NOT NULL
        )
        """
    )


def save_google_oauth_state(state, verifier, browser_hash, redirect_uri, return_to, expires, now):
    with get_connection() as conn:
        _ensure_google_tables(conn)
        conn.execute("DELETE FROM google_oauth_states WHERE expires < ?", (now,))
        conn.execute(
            """
            INSERT INTO google_oauth_states (state, verifier, browser_hash, redirect_uri, return_to, expires)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (state, verifier, browser_hash, redirect_uri, return_to, expires),
        )
        conn.commit()


def consume_google_oauth_state(state, browser_hash, redirect_uri, now):
    with get_connection() as conn:
        conn.execute("BEGIN IMMEDIATE")
        _ensure_google_tables(conn)
        row = conn.execute(
            "SELECT * FROM google_oauth_states WHERE state = ?",
            (state,),
        ).fetchone()
        if (
            not row
            or row["expires"] < now
            or not secrets.compare_digest(row["browser_hash"], browser_hash)
            or row["redirect_uri"] != redirect_uri
        ):
            return None
        conn.execute("DELETE FROM google_oauth_states WHERE state = ?", (state,))
        conn.commit()
        return dict(row)


def resolve_google_identity(info):
    if not info.get("email_verified") or not info.get("sub") or not info.get("email"):
        return "unverified_email", None
    email = info["email"].strip().lower()
    subject = str(info["sub"])
    with get_connection() as conn:
        conn.execute("BEGIN IMMEDIATE")
        _ensure_google_tables(conn)
        found = conn.execute(
            "SELECT user_id FROM google_identities WHERE subject = ?",
            (subject,),
        ).fetchone()
        if found:
            user = conn.execute("SELECT * FROM users WHERE id = ?", (found["user_id"],)).fetchone()
            if not user:
                return "account_link_conflict", None
            conn.commit()
            return "ok", dict(user)

        existing = conn.execute(
            "SELECT * FROM users WHERE LOWER(email) = LOWER(?)",
            (email,),
        ).fetchone()
        if existing:
            if not email.endswith("@gmail.com") and not info.get("hd"):
                return "account_link_required", None
            user_id = existing["id"]
            if conn.execute("SELECT 1 FROM google_identities WHERE user_id = ?", (user_id,)).fetchone():
                return "account_link_conflict", None
        else:
            password = sushihash.make_hash(secrets.token_urlsafe(8))
            inserted = conn.execute(
                """
                INSERT INTO users (email, password_hash, name, created_at, email_verified)
                VALUES (?, ?, ?, ?, 1)
                RETURNING id
                """,
                (
                    email,
                    password,
                    info.get("name") or email.split("@")[0],
                    datetime.now(timezone.utc).isoformat(),
                ),
            ).fetchone()
            user_id = inserted["id"]
        conn.execute(
            "INSERT INTO google_identities (subject, user_id) VALUES (?, ?)",
            (subject, user_id),
        )
        user = conn.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()
        conn.commit()
        return "ok", dict(user)


def _ensure_apple_identities(conn):
    if is_postgres_mode():
        return
    conn.execute(
        """CREATE TABLE IF NOT EXISTS apple_identities (
        subject TEXT PRIMARY KEY, user_id INTEGER NOT NULL UNIQUE,
        FOREIGN KEY(user_id) REFERENCES users(id) ON DELETE CASCADE
    )"""
    )


def resolve_apple_identity(subject, email, name, password_hash, now, account_id=None):
    with get_connection() as conn:
        conn.execute("BEGIN IMMEDIATE")
        _ensure_apple_identities(conn)
        linked = conn.execute(
            "SELECT users.* FROM users JOIN apple_identities ON users.id=apple_identities.user_id WHERE subject=?",
            (subject,),
        ).fetchone()
        if linked:
            if account_id is not None and linked["id"] != account_id:
                return "account_link_conflict", None
            return "ok", linked

        if account_id is not None:
            user = conn.execute("SELECT * FROM users WHERE id=?", (account_id,)).fetchone()
            if user is None:
                return "account_link_required", None
            if conn.execute("SELECT subject FROM apple_identities WHERE user_id=?", (account_id,)).fetchone():
                return "account_link_conflict", None
        else:
            if not email:
                return "email_required", None
            if conn.execute("SELECT id FROM users WHERE LOWER(email) = LOWER(?)", (email,)).fetchone():
                return "account_link_required", None
            inserted = conn.execute(
                """
                INSERT INTO users (email, password_hash, name, created_at, email_verified)
                VALUES (?, ?, ?, ?, 1)
                RETURNING id
                """,
                (email, password_hash, name, str(now)),
            ).fetchone()
            user = conn.execute("SELECT * FROM users WHERE id=?", (inserted["id"],)).fetchone()
        conn.execute("INSERT INTO apple_identities (subject,user_id) VALUES (?,?)", (subject, user["id"]))
        conn.commit()
        return "ok", user


def _ensure_account_verification_table(conn):
    if is_postgres_mode():
        return
    conn.execute(
        """CREATE TABLE IF NOT EXISTS account_email_verifications (
        user_id INTEGER PRIMARY KEY, email TEXT NOT NULL, code_hash TEXT NOT NULL,
        created_at INTEGER NOT NULL, attempts INTEGER NOT NULL DEFAULT 0
    )"""
    )
    conn.execute(
        """CREATE TABLE IF NOT EXISTS account_email_send_limits (
        user_id INTEGER PRIMARY KEY, window_start INTEGER NOT NULL, send_count INTEGER NOT NULL
    )"""
    )


def reserve_email_verification(user_id, email, code_hash, now, cooldown=60):
    with get_connection() as conn:
        conn.execute("BEGIN IMMEDIATE")
        _ensure_account_verification_table(conn)
        user = conn.execute("SELECT email, email_verified FROM users WHERE id = ?", (user_id,)).fetchone()
        if not user:
            return "missing"
        if user["email_verified"]:
            return "verified"
        if user["email"] != email:
            return "changed"
        previous = conn.execute("SELECT created_at FROM account_email_verifications WHERE user_id = ?", (user_id,)).fetchone()
        if previous and now - previous["created_at"] < cooldown:
            return "cooldown"
        limit = conn.execute("SELECT * FROM account_email_send_limits WHERE user_id=?", (user_id,)).fetchone()
        if limit and now - limit["window_start"] < 86400 and limit["send_count"] >= 5:
            return "cooldown"
        window_start = limit["window_start"] if limit and now - limit["window_start"] < 86400 else now
        count = limit["send_count"] + 1 if limit and window_start == limit["window_start"] else 1
        conn.execute(
            """INSERT INTO account_email_send_limits VALUES(?,?,?)
            ON CONFLICT(user_id) DO UPDATE SET window_start=excluded.window_start, send_count=excluded.send_count""",
            (user_id, window_start, count),
        )
        conn.execute(
            """INSERT INTO account_email_verifications(user_id,email,code_hash,created_at,attempts)
            VALUES(?,?,?,?,0) ON CONFLICT(user_id) DO UPDATE SET email=excluded.email,
            code_hash=excluded.code_hash, created_at=excluded.created_at, attempts=0""",
            (user_id, user["email"], code_hash, now),
        )
        conn.commit()
        return user["email"]


def cancel_email_verification(user_id, code_hash):
    with get_connection() as conn:
        _ensure_account_verification_table(conn)
        conn.execute("DELETE FROM account_email_verifications WHERE user_id=? AND code_hash=?", (user_id, code_hash))
        conn.commit()


def confirm_email_verification(user_id, code, now, digest):
    with get_connection() as conn:
        conn.execute("BEGIN IMMEDIATE")
        _ensure_account_verification_table(conn)
        user = conn.execute("SELECT * FROM users WHERE id=?", (user_id,)).fetchone()
        if not user:
            return "missing", None
        row = conn.execute("SELECT * FROM account_email_verifications WHERE user_id=?", (user_id,)).fetchone()
        if not row or row["email"] != user["email"] or now - row["created_at"] > 3600 or row["attempts"] >= 5:
            return "invalid", None
        if not hmac.compare_digest(row["code_hash"], digest(user_id, row["email"], code)):
            conn.execute("UPDATE account_email_verifications SET attempts=attempts+1 WHERE user_id=?", (user_id,))
            conn.commit()
            return "invalid", None
        conn.execute("UPDATE users SET email_verified=1 WHERE id=? AND email=?", (user_id, row["email"]))
        conn.execute("DELETE FROM account_email_verifications WHERE user_id=?", (user_id,))
        user = conn.execute("SELECT * FROM users WHERE id=?", (user_id,)).fetchone()
        conn.commit()
        return "ok", user


def _ensure_pending_registration(conn):
    if is_postgres_mode():
        return
    conn.execute(
        """CREATE TABLE IF NOT EXISTS imsi_users (
        id INTEGER PRIMARY KEY, email TEXT UNIQUE NOT NULL, password_hash TEXT,
        name TEXT, created_at INTEGER NOT NULL, email_code TEXT NOT NULL
    )"""
    )


def make_imsi_user(email, password_hash, name, created_at, email_code):
    with get_connection() as conn:
        conn.execute("BEGIN IMMEDIATE")
        _ensure_pending_registration(conn)
        conn.execute("DELETE FROM imsi_users WHERE email = ?", (email,))
        conn.execute(
            """
            INSERT INTO imsi_users
            (email, password_hash, name, created_at, email_code)
            VALUES (?, ?, ?, ?, ?)
            """,
            (email, password_hash, name, created_at, email_code),
        )
        conn.commit()


def get_imsi_user(email):
    with get_connection() as conn:
        _ensure_pending_registration(conn)
        return conn.execute("SELECT * FROM imsi_users WHERE email = ?", (email,)).fetchone()


def complete_registration(email, code, now, email_verified):
    with get_connection() as conn:
        conn.execute("BEGIN IMMEDIATE")
        _ensure_pending_registration(conn)
        pending = conn.execute("SELECT * FROM imsi_users WHERE email = ?", (email,)).fetchone()
        if pending is None or str(pending["email_code"]) != code:
            return "invalid", None
        if now - pending["created_at"] > 3600:
            conn.execute("DELETE FROM imsi_users WHERE email = ?", (email,))
            conn.commit()
            return "expired", None
        if conn.execute("SELECT id FROM users WHERE LOWER(email) = LOWER(?)", (email,)).fetchone():
            conn.execute("DELETE FROM imsi_users WHERE email = ?", (email,))
            conn.commit()
            return "existing", None
        if not pending["password_hash"] or not pending["name"]:
            return "invalid", None
        inserted = conn.execute(
            """
            INSERT INTO users (email, password_hash, name, created_at, email_verified)
            VALUES (?, ?, ?, ?, ?)
            RETURNING id
            """,
            (email, pending["password_hash"], pending["name"], str(pending["created_at"]), email_verified),
        ).fetchone()
        user = conn.execute("SELECT * FROM users WHERE id = ?", (inserted["id"],)).fetchone()
        conn.execute("DELETE FROM imsi_users WHERE email = ?", (email,))
        conn.commit()
        return "created", user


def delete_imsi_user(email):
    with get_connection() as conn:
        _ensure_pending_registration(conn)
        conn.execute("DELETE FROM imsi_users WHERE email = ?", (email,))
        conn.commit()
