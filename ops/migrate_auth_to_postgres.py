#!/usr/bin/env python3
"""Idempotent migration of Re:hear auth tables from sushisite SQLite (sushiusers.db) to PostgreSQL (auth schema)."""
from __future__ import annotations

import argparse
import sqlite3
from pathlib import Path

import psycopg


REPO_ROOT = Path(__file__).resolve().parents[1]
AUTH_SCHEMA_PATH = REPO_ROOT / "backend" / "auth" / "postgres_schema.sql"


def migrate(sqlite_path: Path, pg_dsn: str) -> dict[str, int]:
    if not sqlite_path.is_file():
        raise FileNotFoundError(f"SQLite auth database not found: {sqlite_path}")

    src = sqlite3.connect(f"file:{sqlite_path}?mode=ro", uri=True)
    src.row_factory = sqlite3.Row
    try:
        tables = {r[0] for r in src.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        counts: dict[str, int] = {}

        with psycopg.connect(pg_dsn) as pg:
            pg.execute(AUTH_SCHEMA_PATH.read_text(encoding="utf-8"))

            if "users" in tables:
                rows = src.execute(
                    "SELECT id, name, email, password_hash, email_verified, created_at FROM users ORDER BY id"
                ).fetchall()
                for r in rows:
                    pg.execute(
                        """
                        INSERT INTO auth.users (id, name, email, password_hash, email_verified, created_at)
                        VALUES (%s, %s, %s, %s, %s, %s)
                        ON CONFLICT (id) DO NOTHING
                        """,
                        (r["id"], r["name"], r["email"], r["password_hash"], r["email_verified"], str(r["created_at"] or "")),
                    )
                pg.execute(
                    "SELECT setval(pg_get_serial_sequence('auth.users', 'id'), COALESCE((SELECT MAX(id) FROM auth.users), 1), true)"
                )
                counts["users"] = pg.execute("SELECT COUNT(*) FROM auth.users").fetchone()[0]

            if "imsi_users" in tables:
                rows = src.execute(
                    "SELECT id, email, password_hash, name, email_code, created_at FROM imsi_users ORDER BY id"
                ).fetchall()
                for r in rows:
                    pg.execute(
                        """
                        INSERT INTO auth.imsi_users (id, email, password_hash, name, email_code, created_at)
                        VALUES (%s, %s, %s, %s, %s, %s)
                        ON CONFLICT (email) DO NOTHING
                        """,
                        (r["id"], r["email"], r["password_hash"], r["name"], str(r["email_code"]), int(r["created_at"])),
                    )
                pg.execute(
                    "SELECT setval(pg_get_serial_sequence('auth.imsi_users', 'id'), COALESCE((SELECT MAX(id) FROM auth.imsi_users), 1), true)"
                )
                counts["imsi_users"] = pg.execute("SELECT COUNT(*) FROM auth.imsi_users").fetchone()[0]

            if "google_identities" in tables:
                rows = src.execute("SELECT subject, user_id FROM google_identities").fetchall()
                for r in rows:
                    pg.execute(
                        """
                        INSERT INTO auth.google_identities (subject, user_id)
                        VALUES (%s, %s)
                        ON CONFLICT (subject) DO NOTHING
                        """,
                        (r["subject"], r["user_id"]),
                    )
                counts["google_identities"] = pg.execute("SELECT COUNT(*) FROM auth.google_identities").fetchone()[0]

            if "apple_identities" in tables:
                rows = src.execute("SELECT subject, user_id FROM apple_identities").fetchall()
                for r in rows:
                    pg.execute(
                        """
                        INSERT INTO auth.apple_identities (subject, user_id)
                        VALUES (%s, %s)
                        ON CONFLICT (subject) DO NOTHING
                        """,
                        (r["subject"], r["user_id"]),
                    )
                counts["apple_identities"] = pg.execute("SELECT COUNT(*) FROM auth.apple_identities").fetchone()[0]

            if "password_reset_tokens" in tables:
                rows = src.execute("SELECT email, code, created_at FROM password_reset_tokens").fetchall()
                for r in rows:
                    pg.execute(
                        """
                        INSERT INTO auth.password_reset_tokens (email, code, created_at)
                        VALUES (%s, %s, %s)
                        ON CONFLICT (email) DO NOTHING
                        """,
                        (r["email"], str(r["code"]), int(r["created_at"])),
                    )
                counts["password_reset_tokens"] = pg.execute("SELECT COUNT(*) FROM auth.password_reset_tokens").fetchone()[0]

            if "account_email_verifications" in tables:
                rows = src.execute(
                    "SELECT user_id, email, code_hash, created_at, attempts FROM account_email_verifications"
                ).fetchall()
                for r in rows:
                    pg.execute(
                        """
                        INSERT INTO auth.account_email_verifications (user_id, email, code_hash, created_at, attempts)
                        VALUES (%s, %s, %s, %s, %s)
                        ON CONFLICT (user_id) DO NOTHING
                        """,
                        (r["user_id"], r["email"], r["code_hash"], int(r["created_at"]), int(r["attempts"])),
                    )
                counts["account_email_verifications"] = pg.execute(
                    "SELECT COUNT(*) FROM auth.account_email_verifications"
                ).fetchone()[0]

            if "account_email_send_limits" in tables:
                rows = src.execute(
                    "SELECT user_id, window_start, send_count FROM account_email_send_limits"
                ).fetchall()
                for r in rows:
                    pg.execute(
                        """
                        INSERT INTO auth.account_email_send_limits (user_id, window_start, send_count)
                        VALUES (%s, %s, %s)
                        ON CONFLICT (user_id) DO NOTHING
                        """,
                        (r["user_id"], int(r["window_start"]), int(r["send_count"])),
                    )
                counts["account_email_send_limits"] = pg.execute(
                    "SELECT COUNT(*) FROM auth.account_email_send_limits"
                ).fetchone()[0]

            pg.commit()
        return counts
    finally:
        src.close()


def main() -> None:
    parser = argparse.ArgumentParser(description="Migrate sushisite auth SQLite DB to Re:hear PostgreSQL auth schema")
    parser.add_argument("--sqlite", required=True, type=Path, help="Path to sushiusers.db")
    parser.add_argument("--pg-dsn", required=True, help="PostgreSQL DSN (e.g. postgresql:///rehear_prod)")
    args = parser.parse_args()
    counts = migrate(args.sqlite, args.pg_dsn)
    for k, v in sorted(counts.items()):
        print(f"auth.{k}: {v}")


if __name__ == "__main__":
    main()
