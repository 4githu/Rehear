-- odi/db/schema.sql

PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS users (
    user_id TEXT PRIMARY KEY,
    auth_id TEXT UNIQUE,
    recent_template TEXT,
    config TEXT NOT NULL,
    created_at TEXT NOT NULL DEFAULT (datetime('now')),
    updated_at TEXT NOT NULL DEFAULT (datetime('now')),

    CHECK (recent_template IS NULL OR json_valid(recent_template)),
    CHECK (json_valid(config))
);

CREATE TABLE IF NOT EXISTS templates (
    template_id TEXT PRIMARY KEY,
    owner_id TEXT NOT NULL,
    template TEXT NOT NULL,
    version INTEGER NOT NULL DEFAULT 1,
    last_used_at TEXT,
    use_count INTEGER NOT NULL DEFAULT 0,
    create_request_hash TEXT,
    created_at TEXT NOT NULL DEFAULT (datetime('now')),
    updated_at TEXT NOT NULL DEFAULT (datetime('now')),

    FOREIGN KEY (owner_id) REFERENCES users(user_id) ON DELETE CASCADE,
    CHECK (json_valid(template))
);

CREATE TABLE IF NOT EXISTS pre_sessions (
    pin_code TEXT PRIMARY KEY,
    template_id TEXT NOT NULL,
    session_id TEXT,
    state TEXT NOT NULL DEFAULT 'waiting',
    expires_at TEXT NOT NULL,
    template_snapshot TEXT,
    request_key TEXT,
    request_hash TEXT,
    created_at TEXT NOT NULL DEFAULT (datetime('now')),

    FOREIGN KEY (template_id) REFERENCES templates(template_id) ON DELETE CASCADE,
    FOREIGN KEY (session_id) REFERENCES sessions(session_id) ON DELETE SET NULL,
    CHECK (state IN ('waiting', 'running', 'finished', 'expired', 'cancelled'))
);

CREATE TABLE IF NOT EXISTS sessions (
    session_id TEXT PRIMARY KEY,
    user_id TEXT NOT NULL,
    template_id TEXT,
    template TEXT NOT NULL,
    feedback TEXT,
    state TEXT NOT NULL DEFAULT 'running',
    started_at TEXT,
    ended_at TEXT,
    created_at TEXT NOT NULL DEFAULT (datetime('now')),
    updated_at TEXT NOT NULL DEFAULT (datetime('now')),

    FOREIGN KEY (user_id) REFERENCES users(user_id) ON DELETE CASCADE,
    FOREIGN KEY (template_id) REFERENCES templates(template_id) ON DELETE SET NULL,
    CHECK (json_valid(template)),
    CHECK (feedback IS NULL OR json_valid(feedback)),
    CHECK (state IN ('running', 'completed', 'failed', 'cancelled'))
);

CREATE INDEX IF NOT EXISTS idx_users_auth_id ON users(auth_id);
CREATE INDEX IF NOT EXISTS idx_templates_owner_id ON templates(owner_id);
CREATE INDEX IF NOT EXISTS idx_pre_sessions_template_id ON pre_sessions(template_id);
CREATE INDEX IF NOT EXISTS idx_pre_sessions_session_id ON pre_sessions(session_id);
CREATE INDEX IF NOT EXISTS idx_pre_sessions_expires_at ON pre_sessions(expires_at);
CREATE INDEX IF NOT EXISTS idx_sessions_user_id ON sessions(user_id);
CREATE INDEX IF NOT EXISTS idx_sessions_template_id ON sessions(template_id);

CREATE TABLE IF NOT EXISTS qa_bookmarks (
    user_id TEXT NOT NULL REFERENCES users(user_id) ON DELETE CASCADE,
    session_id TEXT NOT NULL REFERENCES sessions(session_id) ON DELETE CASCADE,
    question_key TEXT NOT NULL,
    created_at TEXT NOT NULL DEFAULT (datetime('now')),
    PRIMARY KEY(user_id, session_id, question_key)
);

CREATE TABLE IF NOT EXISTS presentation_segments (
    evc_session_id TEXT NOT NULL,
    step INTEGER NOT NULL,
    owner_user_id TEXT,
    pre_session_pin TEXT,
    segment_json TEXT NOT NULL,
    expires_at TEXT,
    created_at TEXT NOT NULL DEFAULT (datetime('now')),
    updated_at TEXT NOT NULL DEFAULT (datetime('now')),
    PRIMARY KEY (evc_session_id, step),
    CHECK (json_valid(segment_json))
);

CREATE TABLE IF NOT EXISTS presentation_audio_recoveries (
    evc_session_id TEXT PRIMARY KEY,
    owner_user_id TEXT NOT NULL,
    pre_session_pin TEXT NOT NULL,
    recovery_json TEXT NOT NULL CHECK (json_valid(recovery_json)),
    expires_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS presentation_reactions (
    evc_session_id TEXT NOT NULL,
    sequence INTEGER NOT NULL,
    owner_user_id TEXT,
    pre_session_pin TEXT,
    reaction_json TEXT NOT NULL,
    expires_at TEXT,
    created_at TEXT NOT NULL DEFAULT (datetime('now')),
    updated_at TEXT NOT NULL DEFAULT (datetime('now')),
    PRIMARY KEY (evc_session_id, sequence),
    CHECK (json_valid(reaction_json))
);

CREATE TABLE IF NOT EXISTS presentation_report_jobs (
    job_id TEXT PRIMARY KEY,
    evc_session_id TEXT NOT NULL,
    request_id TEXT NOT NULL UNIQUE,
    odi_session_id TEXT,
    status TEXT NOT NULL DEFAULT 'queued',
    attempt_count INTEGER NOT NULL DEFAULT 0,
    error_code TEXT,
    created_at TEXT NOT NULL DEFAULT (datetime('now')),
    started_at TEXT,
    finished_at TEXT,
    updated_at TEXT NOT NULL DEFAULT (datetime('now')),
    CHECK (status IN ('queued', 'generating', 'ready', 'failed')),
    FOREIGN KEY (odi_session_id) REFERENCES sessions(session_id) ON DELETE SET NULL
);

CREATE TABLE IF NOT EXISTS presentation_reports (
    report_id TEXT PRIMARY KEY,
    evc_session_id TEXT NOT NULL UNIQUE,
    odi_session_id TEXT,
    version TEXT NOT NULL,
    feedback_json TEXT NOT NULL,
    generator TEXT NOT NULL,
    generated_at TEXT NOT NULL,
    expires_at TEXT,
    created_at TEXT NOT NULL DEFAULT (datetime('now')),
    CHECK (json_valid(feedback_json)),
    FOREIGN KEY (odi_session_id) REFERENCES sessions(session_id) ON DELETE SET NULL
);

CREATE TABLE IF NOT EXISTS presentation_report_contexts (
    evc_session_id TEXT PRIMARY KEY,
    owner_user_id TEXT NOT NULL,
    canonical_request_id TEXT NOT NULL REFERENCES presentation_report_jobs(request_id) ON DELETE CASCADE,
    snapshot_hash TEXT NOT NULL,
    snapshot_json TEXT CHECK (snapshot_json IS NULL OR json_valid(snapshot_json)),
    policy_version TEXT NOT NULL,
    provider_setup_id TEXT NOT NULL,
    lease_token TEXT,
    lease_until TEXT,
    expires_at TEXT NOT NULL,
    run_summary_json TEXT CHECK (run_summary_json IS NULL OR json_valid(run_summary_json)),
    CHECK ((lease_token IS NULL) = (lease_until IS NULL))
);

CREATE TABLE IF NOT EXISTS presentation_report_reassessment_requests (
    request_id TEXT PRIMARY KEY,
    odi_session_id TEXT NOT NULL REFERENCES sessions(session_id) ON DELETE CASCADE,
    lease_token TEXT,
    lease_until TEXT,
    finished_at TEXT,
    CHECK ((lease_token IS NULL) = (lease_until IS NULL))
);
CREATE INDEX IF NOT EXISTS idx_report_reassessment_session
    ON presentation_report_reassessment_requests(odi_session_id);

CREATE INDEX IF NOT EXISTS idx_presentation_segments_expiry ON presentation_segments(expires_at);
CREATE INDEX IF NOT EXISTS idx_presentation_reactions_expiry ON presentation_reactions(expires_at);
CREATE INDEX IF NOT EXISTS idx_report_jobs_evc_session ON presentation_report_jobs(evc_session_id);
CREATE INDEX IF NOT EXISTS idx_reports_odi_session ON presentation_reports(odi_session_id);
CREATE INDEX IF NOT EXISTS idx_report_contexts_expiry ON presentation_report_contexts(expires_at);

CREATE TRIGGER IF NOT EXISTS trg_users_updated_at
AFTER UPDATE ON users
FOR EACH ROW
BEGIN
    UPDATE users
    SET updated_at = datetime('now')
    WHERE user_id = OLD.user_id;
END;

CREATE TRIGGER IF NOT EXISTS trg_templates_updated_at
AFTER UPDATE ON templates
FOR EACH ROW
BEGIN
    UPDATE templates
    SET updated_at = datetime('now')
    WHERE template_id = OLD.template_id;
END;

CREATE TRIGGER IF NOT EXISTS trg_sessions_updated_at
AFTER UPDATE ON sessions
FOR EACH ROW
BEGIN
    UPDATE sessions
    SET updated_at = datetime('now')
    WHERE session_id = OLD.session_id;
END;

CREATE TRIGGER IF NOT EXISTS trg_presentation_segments_updated_at
AFTER UPDATE ON presentation_segments
FOR EACH ROW
BEGIN
    UPDATE presentation_segments
    SET updated_at = datetime('now')
    WHERE evc_session_id = OLD.evc_session_id AND step = OLD.step;
END;

CREATE TRIGGER IF NOT EXISTS trg_presentation_reactions_updated_at
AFTER UPDATE ON presentation_reactions
FOR EACH ROW
BEGIN
    UPDATE presentation_reactions
    SET updated_at = datetime('now')
    WHERE evc_session_id = OLD.evc_session_id AND sequence = OLD.sequence;
END;

CREATE TRIGGER IF NOT EXISTS trg_report_jobs_updated_at
AFTER UPDATE ON presentation_report_jobs
FOR EACH ROW
BEGIN
    UPDATE presentation_report_jobs
    SET updated_at = datetime('now')
    WHERE job_id = OLD.job_id;
END;

CREATE TABLE IF NOT EXISTS practice_attempts (
    attempt_id TEXT PRIMARY KEY,
    request_hash TEXT,
    user_id TEXT NOT NULL REFERENCES users(user_id) ON DELETE CASCADE,
    metric_id TEXT NOT NULL,
    state TEXT NOT NULL DEFAULT 'queued',
    duration_seconds REAL NOT NULL,
    target_seconds INTEGER NOT NULL DEFAULT 60,
    transcript TEXT,
    score INTEGER,
    feedback TEXT,
    error TEXT,
    created_at TEXT NOT NULL,
    completed_at TEXT,
    CHECK(state IN ('queued','analyzing','completed','failed'))
);
CREATE INDEX IF NOT EXISTS idx_practice_user ON practice_attempts(user_id,created_at);

CREATE TABLE IF NOT EXISTS presentation_answer_audio (
    evc_session_id TEXT NOT NULL,
    owner_user_id TEXT NOT NULL REFERENCES users(user_id) ON DELETE CASCADE,
    question_index INTEGER NOT NULL CHECK(question_index >= 0),
    question_id TEXT NOT NULL,
    audio_wav BLOB NOT NULL,
    expires_at TEXT,
    odi_session_id TEXT REFERENCES sessions(session_id) ON DELETE CASCADE,
    PRIMARY KEY(evc_session_id, question_index)
);
CREATE INDEX IF NOT EXISTS idx_answer_audio_report ON presentation_answer_audio(odi_session_id);

-- Preserve earned XP across item deletion; one ledger entry per originating action.
BEGIN IMMEDIATE;
CREATE TABLE IF NOT EXISTS account_xp_events (
    user_id TEXT NOT NULL REFERENCES users(user_id) ON DELETE CASCADE,
    source_type TEXT NOT NULL CHECK(source_type IN ('report','practice')),
    source_id TEXT NOT NULL,
    points INTEGER NOT NULL CHECK(points > 0),
    PRIMARY KEY(user_id, source_type, source_id)
);

INSERT OR IGNORE INTO account_xp_events
    SELECT user_id, 'report', session_id, 100 FROM sessions
    WHERE state='completed' AND feedback IS NOT NULL AND json_extract(template,'$.type') IN ('presentation','interview');
INSERT OR IGNORE INTO account_xp_events
    SELECT user_id, 'practice', attempt_id, 30 FROM practice_attempts
    WHERE state='completed' AND score IS NOT NULL;

-- Replace legacy presentation-only triggers and install the new rules atomically.
DROP TRIGGER IF EXISTS xp_report_insert;
DROP TRIGGER IF EXISTS xp_report_update;
CREATE TRIGGER xp_report_insert AFTER INSERT ON sessions
WHEN NEW.state='completed' AND NEW.feedback IS NOT NULL AND json_extract(NEW.template,'$.type') IN ('presentation','interview')
BEGIN
    INSERT OR IGNORE INTO account_xp_events VALUES (NEW.user_id, 'report', NEW.session_id, 100);
END;
CREATE TRIGGER xp_report_update AFTER UPDATE OF state, feedback ON sessions
WHEN NEW.state='completed' AND NEW.feedback IS NOT NULL AND json_extract(NEW.template,'$.type') IN ('presentation','interview')
BEGIN
    INSERT OR IGNORE INTO account_xp_events VALUES (NEW.user_id, 'report', NEW.session_id, 100);
END;
CREATE TRIGGER IF NOT EXISTS xp_practice_insert AFTER INSERT ON practice_attempts
WHEN NEW.state='completed' AND NEW.score IS NOT NULL
BEGIN
    INSERT OR IGNORE INTO account_xp_events VALUES (NEW.user_id, 'practice', NEW.attempt_id, 30);
END;
CREATE TRIGGER IF NOT EXISTS xp_practice_update AFTER UPDATE OF state, score ON practice_attempts
WHEN NEW.state='completed' AND NEW.score IS NOT NULL
BEGIN
    INSERT OR IGNORE INTO account_xp_events VALUES (NEW.user_id, 'practice', NEW.attempt_id, 30);
END;
COMMIT;
-- A run is an explicit learning journey; legacy attempts remain unlinked.
CREATE TABLE IF NOT EXISTS practice_runs (
    run_id TEXT PRIMARY KEY,
    user_id TEXT NOT NULL REFERENCES users(user_id) ON DELETE CASCADE,
    metric_id TEXT NOT NULL,
    source_session_id TEXT REFERENCES sessions(session_id) ON DELETE SET NULL,
    source_question_index INTEGER,
    source_question_key TEXT,
    origin TEXT NOT NULL CHECK(origin IN ('manual')),
    created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_practice_runs_user ON practice_runs(user_id,created_at);
-- Preserve an owned source reference so deletion or expiry can be reported without copying evidence.
CREATE TABLE IF NOT EXISTS practice_incidents (
    incident_id TEXT PRIMARY KEY,
    user_id TEXT NOT NULL REFERENCES users(user_id) ON DELETE CASCADE,
    source_session_id TEXT NOT NULL,
    evc_session_id TEXT NOT NULL,
    source_step INTEGER NOT NULL CHECK(source_step >= 1),
    idempotency_key TEXT NOT NULL,
    created_at TEXT NOT NULL,
    UNIQUE(user_id, idempotency_key)
);
CREATE TABLE IF NOT EXISTS practice_run_stages (
    run_id TEXT NOT NULL REFERENCES practice_runs(run_id) ON DELETE CASCADE,
    stage TEXT NOT NULL CHECK(stage IN ('baseline','guided_practice','independent_retry','transfer_challenge')),
    attempt_id TEXT NOT NULL UNIQUE REFERENCES practice_attempts(attempt_id) ON DELETE CASCADE,
    PRIMARY KEY(run_id,stage)
);
CREATE TABLE IF NOT EXISTS practice_run_failed_attempts (
    run_id TEXT NOT NULL REFERENCES practice_runs(run_id) ON DELETE CASCADE,
    stage TEXT NOT NULL,
    attempt_id TEXT NOT NULL UNIQUE REFERENCES practice_attempts(attempt_id) ON DELETE CASCADE,
    PRIMARY KEY(run_id,stage,attempt_id)
);
CREATE TABLE IF NOT EXISTS practice_run_followups (
    run_id TEXT NOT NULL REFERENCES practice_runs(run_id) ON DELETE CASCADE,
    session_id TEXT NOT NULL REFERENCES sessions(session_id) ON DELETE CASCADE,
    PRIMARY KEY(run_id,session_id)
);
-- Internal Q&A recovery source; no new public report fields.
CREATE TABLE IF NOT EXISTS presentation_qa (
    evc_session_id TEXT PRIMARY KEY,
    owner_user_id TEXT NOT NULL,
    pre_session_pin TEXT NOT NULL,
    state_json TEXT NOT NULL,
    expires_at TEXT,
    updated_at TEXT NOT NULL
);
