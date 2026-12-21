from contextlib import contextmanager
import sqlite3
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
DB_PATH = (BASE_DIR.parent / "DB" / "sushiusers.db").resolve()
    
@contextmanager
def get_connection():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    try:
        yield conn
    finally:
        conn.close()

def get_user(email=None, user_id=None):
    if email is None and user_id is None:
        return None

    with get_connection() as conn:
        cursor = conn.cursor()

        if user_id is not None:
            cursor.execute(
                "SELECT * FROM users WHERE id = ?",
                (user_id,)
            )
        else:
            cursor.execute(
                "SELECT * FROM users WHERE email = ?",
                (email,)
            )

        user = cursor.fetchone()

        conn.close()

        return user

def create_user(email, password_hash, name, created_at, email_verified=0):
    with get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("INSERT INTO users (email, password_hash, name, created_at, email_verified) VALUES (?, ?, ?, ?, ?)", (email, password_hash, name, created_at, email_verified))
        conn.commit()
        conn.close()

def edit_user(id, email, password_hash, name, email_verified=0):
    with get_connection() as conn:
        cursor = conn.cursor()
        previous = cursor.execute("SELECT email FROM users WHERE id = ?", (id,)).fetchone()
        cursor.execute("UPDATE users SET email = ?, password_hash = ?, name = ?, email_verified = ? WHERE id = ?", (email, password_hash, name, email_verified, id))
        if previous and previous["email"] != email:
            _ensure_account_verification_table(conn)
            conn.execute("DELETE FROM account_email_verifications WHERE user_id = ?", (id,))
        conn.commit()
        conn.close()


def update_password(user_id, password_hash):
    """Update only a password so account profile and verification state are preserved."""
    with get_connection() as conn:
        conn.execute(
            "UPDATE users SET password_hash = ? WHERE id = ?",
            (password_hash, user_id)
        )
        conn.commit()


def _ensure_password_reset_table(conn):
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
            (email, code, created_at)
        )
        conn.commit()


def get_password_reset_code(email):
    with get_connection() as conn:
        _ensure_password_reset_table(conn)
        return conn.execute(
            "SELECT * FROM password_reset_tokens WHERE email = ?",
            (email,)
        ).fetchone()


def delete_password_reset_code(email):
    with get_connection() as conn:
        _ensure_password_reset_table(conn)
        conn.execute("DELETE FROM password_reset_tokens WHERE email = ?", (email,))
        conn.commit()

def delete_user(id):
    with get_connection() as conn:
        cursor = conn.cursor()
        _ensure_apple_identities(conn)
        cursor.execute("DELETE FROM apple_identities WHERE user_id = ?", (id,))
        cursor.execute("DELETE FROM users WHERE id = ?", (id,))
        _ensure_account_verification_table(conn)
        conn.execute("DELETE FROM account_email_verifications WHERE user_id = ?", (id,))
        conn.execute("DELETE FROM account_email_send_limits WHERE user_id = ?", (id,))
        conn.commit()
        conn.close()


def _ensure_apple_identities(conn):
    conn.execute("""CREATE TABLE IF NOT EXISTS apple_identities (
        subject TEXT PRIMARY KEY, user_id INTEGER NOT NULL UNIQUE,
        FOREIGN KEY(user_id) REFERENCES users(id) ON DELETE CASCADE
    )""")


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
            if conn.execute("SELECT id FROM users WHERE email=? COLLATE NOCASE", (email,)).fetchone():
                return "account_link_required", None
            inserted = conn.execute(
                "INSERT INTO users (email,password_hash,name,created_at,email_verified) VALUES (?,?,?,?,1)",
                (email, password_hash, name, now),
            )
            user = conn.execute("SELECT * FROM users WHERE id=?", (inserted.lastrowid,)).fetchone()
        conn.execute("INSERT INTO apple_identities (subject,user_id) VALUES (?,?)", (subject, user["id"]))
        conn.commit()
        return "ok", user

def _ensure_account_verification_table(conn):
    conn.execute("""CREATE TABLE IF NOT EXISTS account_email_verifications (
        user_id INTEGER PRIMARY KEY, email TEXT NOT NULL, code_hash TEXT NOT NULL,
        created_at INTEGER NOT NULL, attempts INTEGER NOT NULL DEFAULT 0
    )""")
    conn.execute("""CREATE TABLE IF NOT EXISTS account_email_send_limits (
        user_id INTEGER PRIMARY KEY, window_start INTEGER NOT NULL, send_count INTEGER NOT NULL
    )""")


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
        conn.execute("""INSERT INTO account_email_send_limits VALUES(?,?,?)
            ON CONFLICT(user_id) DO UPDATE SET window_start=excluded.window_start, send_count=excluded.send_count""",
            (user_id, window_start, count))
        conn.execute("""INSERT INTO account_email_verifications(user_id,email,code_hash,created_at,attempts)
            VALUES(?,?,?,?,0) ON CONFLICT(user_id) DO UPDATE SET email=excluded.email,
            code_hash=excluded.code_hash, created_at=excluded.created_at, attempts=0""",
            (user_id, user["email"], code_hash, now))
        conn.commit()
        return user["email"]


def cancel_email_verification(user_id, code_hash):
    with get_connection() as conn:
        _ensure_account_verification_table(conn)
        conn.execute("DELETE FROM account_email_verifications WHERE user_id=? AND code_hash=?", (user_id, code_hash))
        conn.commit()


def confirm_email_verification(user_id, code, now, digest):
    import hmac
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
    conn.execute("""CREATE TABLE IF NOT EXISTS imsi_users (
        id INTEGER PRIMARY KEY, email TEXT UNIQUE NOT NULL, password_hash TEXT,
        name TEXT, created_at INTEGER NOT NULL, email_code TEXT NOT NULL
    )""")


def make_imsi_user(email, password_hash, name, created_at, email_code):
    with get_connection() as conn:
        conn.execute("BEGIN IMMEDIATE")
        _ensure_pending_registration(conn)
        cursor = conn.cursor()
        cursor.execute("DELETE FROM imsi_users WHERE email = ?", (email,))

        cursor.execute(
            """
            INSERT INTO imsi_users
            (email, password_hash, name, created_at, email_code)
            VALUES (?, ?, ?, ?, ?)
            """,
            (email, password_hash, name, created_at, email_code)
        )

        conn.commit()
        conn.close()

def get_imsi_user(email):
    with get_connection() as conn:
        _ensure_pending_registration(conn)
        cursor = conn.cursor()
        cursor.execute("SELECT * FROM imsi_users WHERE email = ?", (email,))
        user = cursor.fetchone()
        conn.close()
        return user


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
        if conn.execute("SELECT id FROM users WHERE email = ? COLLATE NOCASE", (email,)).fetchone():
            conn.execute("DELETE FROM imsi_users WHERE email = ?", (email,))
            conn.commit()
            return "existing", None
        if not pending["password_hash"] or not pending["name"]:
            return "invalid", None
        cursor = conn.execute(
            "INSERT INTO users (email, password_hash, name, created_at, email_verified) VALUES (?, ?, ?, ?, ?)",
            (email, pending["password_hash"], pending["name"], pending["created_at"], email_verified),
        )
        user = conn.execute("SELECT * FROM users WHERE id = ?", (cursor.lastrowid,)).fetchone()
        conn.execute("DELETE FROM imsi_users WHERE email = ?", (email,))
        conn.commit()
        return "created", user

def delete_imsi_user(email):
    with get_connection() as conn:
        _ensure_pending_registration(conn)
        cursor = conn.cursor()
        cursor.execute("DELETE FROM imsi_users WHERE email = ?", (email,))
        conn.commit()
        conn.close()
