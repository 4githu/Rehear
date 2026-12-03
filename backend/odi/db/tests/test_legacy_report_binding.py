"""Legacy PIN resolution must never infer ownership from the PIN alone."""
from odi.db import odidb
from odi.EVC.tests.test_report_followup import init_test_db, create_linked_pre_session


def test_legacy_resolution_is_unique_owned_and_current(tmp_path):
    path = tmp_path / 'legacy.db'
    init_test_db(path)
    _, pin = create_linked_pre_session(path)
    with odidb.get_conn(path) as conn:
        conn.execute("UPDATE pre_sessions SET created_at='2026-01-02 00:00:00' WHERE pin_code=?", (pin,))
        def add(evc, owner, created, step=1):
            conn.execute("INSERT INTO presentation_segments(evc_session_id,step,owner_user_id,pre_session_pin,segment_json,created_at) VALUES(?,?,?,?,?,?)",
                         (evc, step, owner, pin, '{}', created))
        add('old', 'owner', '2026-01-01 00:00:00')
        add('foreign', 'other', '2026-01-03 00:00:00')
        add('current', 'owner', '2026-01-03 00:00:00')
    assert odidb.get_evc_session_id_by_pre_session_pin(pin, db_path=path) == 'current'
    odidb.start_report_job(evc_session_id='current', request_id='request', db_path=path)
    assert odidb.get_pre_session_by_pin(pin, db_path=path)['report_status'] == 'generating'
    with odidb.get_conn(path) as conn:
        add = lambda evc: conn.execute("INSERT INTO presentation_segments(evc_session_id,step,owner_user_id,pre_session_pin,segment_json,created_at) VALUES(?,1,'owner',?,'{}','2026-01-03 00:00:00')", (evc, pin))
        add('ambiguous')
    assert odidb.get_evc_session_id_by_pre_session_pin(pin, db_path=path) is None
    assert odidb.get_report_job_by_pre_session_pin(pin, db_path=path) is None
    with odidb.get_conn(path) as conn:
        conn.execute("DELETE FROM presentation_segments WHERE evc_session_id='ambiguous'")
        conn.execute("INSERT INTO presentation_segments(evc_session_id,step,owner_user_id,pre_session_pin,segment_json,created_at) VALUES('current',2,'other',?,'{}','2026-01-03 00:00:00')", (pin,))
    assert odidb.get_evc_session_id_by_pre_session_pin(pin, db_path=path) is None
    with odidb.get_conn(path) as conn:
        assert conn.execute('SELECT evc_session_id FROM pre_sessions WHERE pin_code=?', (pin,)).fetchone()[0] is None
