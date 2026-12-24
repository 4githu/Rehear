"""PostgreSQL adapter with sqlite3.Connection-compatible interface for odidb.py.

Activated when REHEAR_DATABASE_URL (or DATABASE_URL) starts with postgres:// or postgresql://.
Keeps full backwards compatibility with sqlite3.Row indexing (row["col"], row[0], dict(row)).
"""
from __future__ import annotations

import os
import re
import sqlite3
from pathlib import Path
from typing import Any, Iterable

try:
    import psycopg
except ImportError:  # pragma: no cover - optional when running SQLite-only
    psycopg = None  # type: ignore[assignment]

INTEGRITY_ERRORS: tuple[type[BaseException], ...] = (
    (sqlite3.IntegrityError, psycopg.IntegrityError)
    if psycopg is not None
    else (sqlite3.IntegrityError,)
)

_PG_PREFIXES = ("postgresql://", "postgres://")
_INSERT_OR_IGNORE_RE = re.compile(r"\bINSERT\s+OR\s+IGNORE\s+INTO\b", re.IGNORECASE)
_SCHEMA_IDENT_RE = re.compile(r"^[a-zA-Z_][a-zA-Z0-9_]*$")


def is_postgres_dsn(value: Any) -> bool:
    return isinstance(value, str) and value.startswith(_PG_PREFIXES)


def resolve_postgres_dsn(db_path: Any, default_db_path: Path) -> str | None:
    """Return PostgreSQL DSN if PostgreSQL should be used for this call, else None (SQLite)."""
    if is_postgres_dsn(db_path):
        return str(db_path)
    env_dsn = os.environ.get("REHEAR_DATABASE_URL") or os.environ.get("DATABASE_URL") or ""
    if not is_postgres_dsn(env_dsn):
        return None
    # If caller explicitly passed a different SQLite file path (e.g., isolated unit test tmp_path),
    # respect that explicit SQLite path instead of hijacking it to PostgreSQL.
    if db_path is None:
        return env_dsn
    try:
        if Path(db_path).resolve() == Path(default_db_path).resolve():
            return env_dsn
    except OSError:
        return None
    return None


def translate_qmark_sql(sql: str) -> str:
    """Convert SQLite '?' placeholders to psycopg '%s' while ignoring quoted literals and escaping '%'."""
    stripped = sql.strip()
    if stripped.upper() == "BEGIN IMMEDIATE":
        return ""
    sql = _INSERT_OR_IGNORE_RE.sub("INSERT INTO", sql)
    had_insert_or_ignore = sql != stripped and _INSERT_OR_IGNORE_RE.search(stripped) is not None

    out: list[str] = []
    in_single = False
    in_double = False
    i = 0
    n = len(sql)
    while i < n:
        ch = sql[i]
        if ch == "'" and not in_double:
            if in_single and i + 1 < n and sql[i + 1] == "'":
                out.append("''")
                i += 2
                continue
            in_single = not in_single
            out.append(ch)
        elif ch == '"' and not in_single:
            in_double = not in_double
            out.append(ch)
        elif ch == "?" and not in_single and not in_double:
            out.append("%s")
        elif ch == "%" and not in_single and not in_double:
            out.append("%%")
        else:
            out.append(ch)
        i += 1
    result = "".join(out)
    if had_insert_or_ignore and "ON CONFLICT" not in result.upper():
        result = result.rstrip().rstrip(";") + " ON CONFLICT DO NOTHING"
    return result


class HybridRow(dict):
    """Dict-like row that also supports integer indexing like sqlite3.Row."""

    def __init__(self, columns: tuple[str, ...], values: tuple[Any, ...]):
        super().__init__(zip(columns, values))
        self._values = values

    def __getitem__(self, key: Any) -> Any:
        if isinstance(key, (int, slice)):
            return self._values[key]
        return super().__getitem__(key)


def _hybrid_row_factory(cursor: Any):
    desc = cursor.description
    if desc is None:
        return lambda values: values
    columns = tuple(col.name for col in desc)
    return lambda values: HybridRow(columns, tuple(values))


class _NoOpCursor:
    rowcount = 0

    def fetchone(self):
        return None

    def fetchall(self):
        return []


class _PgCursor:
    def __init__(self, conn: "PgConnection"):
        self._conn = conn
        self._cur: Any = _NoOpCursor()

    def execute(self, sql: str, params: Iterable[Any] | None = None):
        self._cur = self._conn.execute(sql, params)
        return self

    def fetchone(self):
        return self._cur.fetchone()

    def fetchall(self):
        return self._cur.fetchall()

    @property
    def rowcount(self):
        return self._cur.rowcount


class PgConnection:
    """Thin sqlite3.Connection-like wrapper around a psycopg.Connection."""

    def __init__(self, dsn: str, search_path: str | None = None):
        if psycopg is None:
            raise RuntimeError("psycopg is required for PostgreSQL mode (pip install 'psycopg[binary]')")
        self._conn = psycopg.connect(dsn, row_factory=_hybrid_row_factory)
        if search_path is not None:
            if not _SCHEMA_IDENT_RE.fullmatch(search_path):
                self._conn.close()
                raise ValueError(f"Invalid PostgreSQL search_path identifier: {search_path!r}")
            self._conn.execute(f"SET search_path TO {search_path}, public")
            self._conn.commit()

    def cursor(self) -> _PgCursor:
        return _PgCursor(self)

    def __enter__(self) -> "PgConnection":
        return self

    def __exit__(self, exc_type, exc, tb) -> None:
        if self._conn.closed:
            return
        try:
            if exc_type is None:
                self._conn.commit()
            else:
                self._conn.rollback()
        finally:
            self._conn.close()

    def execute(self, sql: str, params: Iterable[Any] | None = None):
        translated = translate_qmark_sql(sql)
        if not translated:
            return _NoOpCursor()
        if params is None:
            return self._conn.execute(translated)
        return self._conn.execute(translated, tuple(params))

    def executemany(self, sql: str, seq_of_params: Iterable[Iterable[Any]]):
        translated = translate_qmark_sql(sql)
        if not translated:
            return _NoOpCursor()
        cur = self._conn.cursor()
        cur.executemany(translated, [tuple(p) for p in seq_of_params])
        return cur

    def executescript(self, sql: str) -> None:
        self._conn.execute(sql)

    def commit(self) -> None:
        self._conn.commit()

    def rollback(self) -> None:
        self._conn.rollback()

    def close(self) -> None:
        if not self._conn.closed:
            self._conn.close()
