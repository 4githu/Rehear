"""Rehearsal script: copy SQLite odi.db -> PostgreSQL and verify row counts & integrity.

Reads SQLite in read-only mode (never mutates production SQLite).
"""
from __future__ import annotations
import argparse, sqlite3, sys
from pathlib import Path
import psycopg

TABLE_ORDER = [
    'users',
    'templates',
    'sessions',
    'pre_sessions',
    'account_xp_events',
    'practice_attempts',
    'practice_incidents',
    'practice_runs',
    'practice_run_stages',
    'practice_run_failed_attempts',
    'practice_run_followups',
    'presentation_answer_audio',
    'presentation_audio_recoveries',
    'presentation_qa',
    'presentation_reactions',
    'presentation_report_jobs',
    'presentation_report_contexts',
    'presentation_report_reassessment_requests',
    'presentation_reports',
    'presentation_segments',
    'qa_bookmarks',
]


def migrate(sqlite_path: Path, pg_dsn: str, schema_sql: Path, *, truncate: bool = True) -> dict:
    src = sqlite3.connect(f'file:{sqlite_path}?mode=ro', uri=True)
    src.row_factory = sqlite3.Row
    src_tables = {r[0] for r in src.execute("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'")}
    summary = {}
    with psycopg.connect(pg_dsn) as pg:
        with pg.cursor() as cur:
            cur.execute(schema_sql.read_text(encoding='utf-8'))
            if truncate:
                cur.execute('TRUNCATE TABLE ' + ', '.join(reversed(TABLE_ORDER)) + ' CASCADE')
            # Disable XP/updated_at user triggers during bulk load so historical timestamps & XP stay exact.
            for tbl in ('users', 'templates', 'sessions', 'practice_attempts',
                        'presentation_reactions', 'presentation_segments', 'presentation_report_jobs'):
                cur.execute(f'ALTER TABLE {tbl} DISABLE TRIGGER USER')
            for tbl in TABLE_ORDER:
                if tbl not in src_tables:
                    summary[tbl] = {'src': 0, 'dst': 0, 'match': True}
                    continue
                cols = [r[1] for r in src.execute(f'PRAGMA table_info("{tbl}")')]
                rows = [tuple(row[c] for c in cols) for row in src.execute(f'SELECT {", ".join(cols)} FROM "{tbl}"')]
                if rows:
                    placeholders = ', '.join(['%s'] * len(cols))
                    col_list = ', '.join(cols)
                    cur.executemany(f'INSERT INTO {tbl} ({col_list}) VALUES ({placeholders})', rows)
                cur.execute(f'SELECT COUNT(*) FROM {tbl}')
                dst_cnt = cur.fetchone()[0]
                summary[tbl] = {'src': len(rows), 'dst': dst_cnt, 'match': len(rows) == dst_cnt}
            for tbl in ('users', 'templates', 'sessions', 'practice_attempts',
                        'presentation_reactions', 'presentation_segments', 'presentation_report_jobs'):
                cur.execute(f'ALTER TABLE {tbl} ENABLE TRIGGER USER')
        pg.commit()
    src.close()
    return summary


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--sqlite', type=Path, required=True)
    parser.add_argument('--dsn', required=True)
    parser.add_argument('--schema', type=Path, default=Path(__file__).resolve().parents[1] / 'backend/odi/db/postgres_schema.sql')
    args = parser.parse_args()
    summary = migrate(args.sqlite, args.dsn, args.schema)
    mismatches = [k for k, v in summary.items() if not v['match']]
    total = sum(v['dst'] for v in summary.values())
    for k, v in summary.items():
        if v['src'] or not v['match']:
            print(f"  {k}: src={v['src']} dst={v['dst']} match={v['match']}")
    print(f"TOTAL migrated rows: {total}, tables: {len(summary)}, mismatches: {len(mismatches)}")
    if mismatches:
        sys.exit(1)


if __name__ == '__main__':
    main()
