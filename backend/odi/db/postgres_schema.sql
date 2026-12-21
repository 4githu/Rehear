-- Re:hear ODI PostgreSQL 17 schema
-- 21 tables, 17 indexes, 10 triggers + SQLite compatibility functions (json_extract, julianday)

CREATE OR REPLACE FUNCTION rehear_utc_now_text() RETURNS TEXT AS $$
BEGIN
    RETURN to_char(timezone('UTC', now()), 'YYYY-MM-DD HH24:MI:SS');
END;
$$ LANGUAGE plpgsql VOLATILE;

CREATE OR REPLACE FUNCTION rehear_is_valid_json(val TEXT) RETURNS BOOLEAN AS $$
BEGIN
    IF val IS NULL THEN
        RETURN TRUE;
    END IF;
    PERFORM val::jsonb;
    RETURN TRUE;
EXCEPTION WHEN invalid_text_representation THEN
    RETURN FALSE;
END;
$$ LANGUAGE plpgsql IMMUTABLE;

CREATE OR REPLACE FUNCTION rehear_set_updated_at() RETURNS TRIGGER AS $$
BEGIN
    NEW.updated_at := rehear_utc_now_text();
    RETURN NEW;
END;
$$ LANGUAGE plpgsql;

-- SQLite-compatible json_extract(doc, '$.a.b') -> TEXT
CREATE OR REPLACE FUNCTION json_extract(doc TEXT, path TEXT) RETURNS TEXT AS $$
DECLARE
    parts TEXT[];
    val JSONB;
BEGIN
    IF doc IS NULL OR path IS NULL OR left(path, 2) <> '$.' THEN
        RETURN NULL;
    END IF;
    parts := string_to_array(substr(path, 3), '.');
    val := doc::jsonb #> parts;
    IF val IS NULL OR jsonb_typeof(val) = 'null' THEN
        RETURN NULL;
    END IF;
    RETURN doc::jsonb #>> parts;
EXCEPTION WHEN others THEN
    RETURN NULL;
END;
$$ LANGUAGE plpgsql IMMUTABLE;

-- SQLite-compatible julianday(ts) and julianday(ts, modifier)
CREATE OR REPLACE FUNCTION julianday(ts TEXT) RETURNS DOUBLE PRECISION AS $$
DECLARE
    parsed TIMESTAMPTZ;
BEGIN
    IF ts IS NULL OR btrim(ts) = '' THEN
        RETURN NULL;
    END IF;
    IF lower(ts) = 'now' THEN
        parsed := now();
    ELSIF ts ~ '(Z|[+-][0-9]{2}:?[0-9]{2})$' THEN
        parsed := ts::timestamptz;
    ELSE
        parsed := (ts::timestamp AT TIME ZONE 'UTC');
    END IF;
    RETURN EXTRACT(EPOCH FROM parsed) / 86400.0 + 2440587.5;
EXCEPTION WHEN others THEN
    RETURN NULL;
END;
$$ LANGUAGE plpgsql STABLE;

CREATE OR REPLACE FUNCTION julianday(ts TEXT, modifier TEXT) RETURNS DOUBLE PRECISION AS $$
DECLARE
    parsed TIMESTAMPTZ;
BEGIN
    IF ts IS NULL OR btrim(ts) = '' THEN
        RETURN NULL;
    END IF;
    IF lower(ts) = 'now' THEN
        parsed := now();
    ELSIF ts ~ '(Z|[+-][0-9]{2}:?[0-9]{2})$' THEN
        parsed := ts::timestamptz;
    ELSE
        parsed := (ts::timestamp AT TIME ZONE 'UTC');
    END IF;
    IF modifier IS NOT NULL AND btrim(modifier) <> '' THEN
        parsed := parsed + modifier::interval;
    END IF;
    RETURN EXTRACT(EPOCH FROM parsed) / 86400.0 + 2440587.5;
EXCEPTION WHEN others THEN
    RETURN NULL;
END;
$$ LANGUAGE plpgsql STABLE;

-- 1. users
CREATE TABLE IF NOT EXISTS users (
    user_id TEXT PRIMARY KEY,
    auth_id TEXT UNIQUE,
    recent_template TEXT,
    config TEXT NOT NULL,
    created_at TEXT NOT NULL DEFAULT rehear_utc_now_text(),
    updated_at TEXT NOT NULL DEFAULT rehear_utc_now_text(),
    CHECK (recent_template IS NULL OR rehear_is_valid_json(recent_template)),
    CHECK (rehear_is_valid_json(config))
);

-- 2. templates
CREATE TABLE IF NOT EXISTS templates (
    template_id TEXT PRIMARY KEY,
    owner_id TEXT NOT NULL REFERENCES users(user_id) ON DELETE CASCADE,
    template TEXT NOT NULL,
    version INTEGER NOT NULL DEFAULT 1,
    last_used_at TEXT,
    use_count INTEGER NOT NULL DEFAULT 0,
    create_request_hash TEXT,
    created_at TEXT NOT NULL DEFAULT rehear_utc_now_text(),
    updated_at TEXT NOT NULL DEFAULT rehear_utc_now_text(),
    CHECK (rehear_is_valid_json(template))
);

-- 3. sessions
CREATE TABLE IF NOT EXISTS sessions (
    session_id TEXT PRIMARY KEY,
    user_id TEXT NOT NULL REFERENCES users(user_id) ON DELETE CASCADE,
    template_id TEXT REFERENCES templates(template_id) ON DELETE SET NULL,
    template TEXT NOT NULL,
    feedback TEXT,
    state TEXT NOT NULL DEFAULT 'running',
    started_at TEXT,
    ended_at TEXT,
    created_at TEXT NOT NULL DEFAULT rehear_utc_now_text(),
    updated_at TEXT NOT NULL DEFAULT rehear_utc_now_text(),
    CHECK (rehear_is_valid_json(template)),
    CHECK (feedback IS NULL OR rehear_is_valid_json(feedback)),
    CHECK (state IN ('running', 'completed', 'failed', 'cancelled'))
);

-- 4. pre_sessions
CREATE TABLE IF NOT EXISTS pre_sessions (
    pin_code TEXT PRIMARY KEY,
    template_id TEXT NOT NULL REFERENCES templates(template_id) ON DELETE CASCADE,
    session_id TEXT REFERENCES sessions(session_id) ON DELETE SET NULL,
    state TEXT NOT NULL DEFAULT 'waiting',
    expires_at TEXT NOT NULL,
    template_snapshot TEXT,
    request_key TEXT,
    request_hash TEXT,
    created_at TEXT NOT NULL DEFAULT rehear_utc_now_text(),
    evc_session_id TEXT,
    CHECK (state IN ('waiting', 'running', 'finished', 'expired', 'cancelled'))
);

-- 5. account_xp_events
CREATE TABLE IF NOT EXISTS account_xp_events (
    user_id TEXT NOT NULL REFERENCES users(user_id) ON DELETE CASCADE,
    source_type TEXT NOT NULL CHECK (source_type IN ('report', 'practice')),
    source_id TEXT NOT NULL,
    points INTEGER NOT NULL CHECK (points > 0),
    PRIMARY KEY (user_id, source_type, source_id)
);

-- 6. practice_attempts
CREATE TABLE IF NOT EXISTS practice_attempts (
    attempt_id TEXT PRIMARY KEY,
    request_hash TEXT,
    user_id TEXT NOT NULL REFERENCES users(user_id) ON DELETE CASCADE,
    metric_id TEXT NOT NULL,
    state TEXT NOT NULL DEFAULT 'queued',
    duration_seconds DOUBLE PRECISION NOT NULL,
    target_seconds INTEGER NOT NULL DEFAULT 60,
    transcript TEXT,
    score INTEGER,
    feedback TEXT,
    error TEXT,
    created_at TEXT NOT NULL,
    completed_at TEXT,
    CHECK (state IN ('queued', 'analyzing', 'completed', 'failed'))
);

-- 7. practice_incidents
CREATE TABLE IF NOT EXISTS practice_incidents (
    incident_id TEXT PRIMARY KEY,
    user_id TEXT NOT NULL REFERENCES users(user_id) ON DELETE CASCADE,
    source_session_id TEXT NOT NULL,
    evc_session_id TEXT NOT NULL,
    source_step INTEGER NOT NULL CHECK (source_step >= 1),
    idempotency_key TEXT NOT NULL,
    created_at TEXT NOT NULL,
    UNIQUE (user_id, idempotency_key)
);

-- 8. practice_runs
CREATE TABLE IF NOT EXISTS practice_runs (
    run_id TEXT PRIMARY KEY,
    user_id TEXT NOT NULL REFERENCES users(user_id) ON DELETE CASCADE,
    metric_id TEXT NOT NULL,
    source_session_id TEXT REFERENCES sessions(session_id) ON DELETE SET NULL,
    source_question_index INTEGER,
    source_question_key TEXT,
    origin TEXT NOT NULL CHECK (origin IN ('manual')),
    created_at TEXT NOT NULL
);

-- 9. practice_run_stages
CREATE TABLE IF NOT EXISTS practice_run_stages (
    run_id TEXT NOT NULL REFERENCES practice_runs(run_id) ON DELETE CASCADE,
    stage TEXT NOT NULL CHECK (stage IN ('baseline', 'guided_practice', 'independent_retry', 'transfer_challenge')),
    attempt_id TEXT NOT NULL UNIQUE REFERENCES practice_attempts(attempt_id) ON DELETE CASCADE,
    PRIMARY KEY (run_id, stage)
);

-- 10. practice_run_failed_attempts
CREATE TABLE IF NOT EXISTS practice_run_failed_attempts (
    run_id TEXT NOT NULL REFERENCES practice_runs(run_id) ON DELETE CASCADE,
    stage TEXT NOT NULL,
    attempt_id TEXT NOT NULL UNIQUE REFERENCES practice_attempts(attempt_id) ON DELETE CASCADE,
    PRIMARY KEY (run_id, stage, attempt_id)
);

-- 11. practice_run_followups
CREATE TABLE IF NOT EXISTS practice_run_followups (
    run_id TEXT NOT NULL REFERENCES practice_runs(run_id) ON DELETE CASCADE,
    session_id TEXT NOT NULL REFERENCES sessions(session_id) ON DELETE CASCADE,
    PRIMARY KEY (run_id, session_id)
);

-- 12. presentation_answer_audio
CREATE TABLE IF NOT EXISTS presentation_answer_audio (
    evc_session_id TEXT NOT NULL,
    owner_user_id TEXT NOT NULL REFERENCES users(user_id) ON DELETE CASCADE,
    question_index INTEGER NOT NULL CHECK (question_index >= 0),
    question_id TEXT NOT NULL,
    audio_wav BYTEA NOT NULL,
    expires_at TEXT,
    odi_session_id TEXT REFERENCES sessions(session_id) ON DELETE CASCADE,
    PRIMARY KEY (evc_session_id, question_index)
);

-- 13. presentation_audio_recoveries
CREATE TABLE IF NOT EXISTS presentation_audio_recoveries (
    evc_session_id TEXT PRIMARY KEY,
    owner_user_id TEXT NOT NULL,
    pre_session_pin TEXT NOT NULL,
    recovery_json TEXT NOT NULL CHECK (rehear_is_valid_json(recovery_json)),
    expires_at TEXT NOT NULL
);

-- 14. presentation_qa
CREATE TABLE IF NOT EXISTS presentation_qa (
    evc_session_id TEXT PRIMARY KEY,
    owner_user_id TEXT NOT NULL,
    pre_session_pin TEXT NOT NULL,
    state_json TEXT NOT NULL,
    expires_at TEXT,
    updated_at TEXT NOT NULL
);

-- 15. presentation_reactions
CREATE TABLE IF NOT EXISTS presentation_reactions (
    evc_session_id TEXT NOT NULL,
    sequence INTEGER NOT NULL,
    owner_user_id TEXT,
    pre_session_pin TEXT,
    reaction_json TEXT NOT NULL CHECK (rehear_is_valid_json(reaction_json)),
    expires_at TEXT,
    created_at TEXT NOT NULL DEFAULT rehear_utc_now_text(),
    updated_at TEXT NOT NULL DEFAULT rehear_utc_now_text(),
    PRIMARY KEY (evc_session_id, sequence)
);

-- 16. presentation_report_jobs
CREATE TABLE IF NOT EXISTS presentation_report_jobs (
    job_id TEXT PRIMARY KEY,
    evc_session_id TEXT NOT NULL,
    request_id TEXT NOT NULL UNIQUE,
    odi_session_id TEXT REFERENCES sessions(session_id) ON DELETE SET NULL,
    status TEXT NOT NULL DEFAULT 'queued',
    attempt_count INTEGER NOT NULL DEFAULT 0,
    error_code TEXT,
    created_at TEXT NOT NULL DEFAULT rehear_utc_now_text(),
    started_at TEXT,
    finished_at TEXT,
    updated_at TEXT NOT NULL DEFAULT rehear_utc_now_text(),
    CHECK (status IN ('queued', 'generating', 'ready', 'failed'))
);

-- 17. presentation_report_contexts
CREATE TABLE IF NOT EXISTS presentation_report_contexts (
    evc_session_id TEXT PRIMARY KEY,
    owner_user_id TEXT NOT NULL,
    canonical_request_id TEXT NOT NULL REFERENCES presentation_report_jobs(request_id) ON DELETE CASCADE,
    snapshot_hash TEXT NOT NULL,
    snapshot_json TEXT CHECK (snapshot_json IS NULL OR rehear_is_valid_json(snapshot_json)),
    policy_version TEXT NOT NULL,
    provider_setup_id TEXT NOT NULL,
    lease_token TEXT,
    lease_until TEXT,
    expires_at TEXT NOT NULL,
    run_summary_json TEXT CHECK (run_summary_json IS NULL OR rehear_is_valid_json(run_summary_json)),
    CHECK ((lease_token IS NULL) = (lease_until IS NULL))
);

-- 18. presentation_report_reassessment_requests
CREATE TABLE IF NOT EXISTS presentation_report_reassessment_requests (
    request_id TEXT PRIMARY KEY,
    odi_session_id TEXT NOT NULL REFERENCES sessions(session_id) ON DELETE CASCADE,
    lease_token TEXT,
    lease_until TEXT,
    finished_at TEXT,
    CHECK ((lease_token IS NULL) = (lease_until IS NULL))
);

-- 19. presentation_reports
CREATE TABLE IF NOT EXISTS presentation_reports (
    report_id TEXT PRIMARY KEY,
    evc_session_id TEXT NOT NULL UNIQUE,
    odi_session_id TEXT REFERENCES sessions(session_id) ON DELETE SET NULL,
    version TEXT NOT NULL,
    feedback_json TEXT NOT NULL CHECK (rehear_is_valid_json(feedback_json)),
    generator TEXT NOT NULL,
    generated_at TEXT NOT NULL,
    expires_at TEXT,
    created_at TEXT NOT NULL DEFAULT rehear_utc_now_text()
);

-- 20. presentation_segments
CREATE TABLE IF NOT EXISTS presentation_segments (
    evc_session_id TEXT NOT NULL,
    step INTEGER NOT NULL,
    owner_user_id TEXT,
    pre_session_pin TEXT,
    segment_json TEXT NOT NULL CHECK (rehear_is_valid_json(segment_json)),
    expires_at TEXT,
    created_at TEXT NOT NULL DEFAULT rehear_utc_now_text(),
    updated_at TEXT NOT NULL DEFAULT rehear_utc_now_text(),
    analysis_origin TEXT CHECK (analysis_origin IS NULL OR analysis_origin = 'evc_live'),
    PRIMARY KEY (evc_session_id, step)
);

-- 21. qa_bookmarks
CREATE TABLE IF NOT EXISTS qa_bookmarks (
    user_id TEXT NOT NULL REFERENCES users(user_id) ON DELETE CASCADE,
    session_id TEXT NOT NULL REFERENCES sessions(session_id) ON DELETE CASCADE,
    question_key TEXT NOT NULL,
    created_at TEXT NOT NULL DEFAULT rehear_utc_now_text(),
    PRIMARY KEY (user_id, session_id, question_key)
);

-- Indexes (17)
CREATE INDEX IF NOT EXISTS idx_answer_audio_report ON presentation_answer_audio(odi_session_id);
CREATE INDEX IF NOT EXISTS idx_practice_runs_user ON practice_runs(user_id, created_at);
CREATE INDEX IF NOT EXISTS idx_practice_user ON practice_attempts(user_id, created_at);
CREATE UNIQUE INDEX IF NOT EXISTS idx_pre_request ON pre_sessions(request_key) WHERE request_key IS NOT NULL;
CREATE INDEX IF NOT EXISTS idx_pre_sessions_expires_at ON pre_sessions(expires_at);
CREATE INDEX IF NOT EXISTS idx_pre_sessions_session_id ON pre_sessions(session_id);
CREATE INDEX IF NOT EXISTS idx_pre_sessions_template_id ON pre_sessions(template_id);
CREATE INDEX IF NOT EXISTS idx_presentation_reactions_expiry ON presentation_reactions(expires_at);
CREATE INDEX IF NOT EXISTS idx_presentation_segments_expiry ON presentation_segments(expires_at);
CREATE INDEX IF NOT EXISTS idx_report_contexts_expiry ON presentation_report_contexts(expires_at);
CREATE INDEX IF NOT EXISTS idx_report_jobs_evc_session ON presentation_report_jobs(evc_session_id);
CREATE INDEX IF NOT EXISTS idx_report_reassessment_session ON presentation_report_reassessment_requests(odi_session_id);
CREATE INDEX IF NOT EXISTS idx_reports_odi_session ON presentation_reports(odi_session_id);
CREATE INDEX IF NOT EXISTS idx_sessions_template_id ON sessions(template_id);
CREATE INDEX IF NOT EXISTS idx_sessions_user_id ON sessions(user_id);
CREATE INDEX IF NOT EXISTS idx_templates_owner_id ON templates(owner_id);
CREATE INDEX IF NOT EXISTS idx_users_auth_id ON users(auth_id);

-- Triggers: updated_at (6)
DROP TRIGGER IF EXISTS trg_presentation_reactions_updated_at ON presentation_reactions;
CREATE TRIGGER trg_presentation_reactions_updated_at BEFORE UPDATE ON presentation_reactions FOR EACH ROW EXECUTE FUNCTION rehear_set_updated_at();

DROP TRIGGER IF EXISTS trg_presentation_segments_updated_at ON presentation_segments;
CREATE TRIGGER trg_presentation_segments_updated_at BEFORE UPDATE ON presentation_segments FOR EACH ROW EXECUTE FUNCTION rehear_set_updated_at();

DROP TRIGGER IF EXISTS trg_report_jobs_updated_at ON presentation_report_jobs;
CREATE TRIGGER trg_report_jobs_updated_at BEFORE UPDATE ON presentation_report_jobs FOR EACH ROW EXECUTE FUNCTION rehear_set_updated_at();

DROP TRIGGER IF EXISTS trg_sessions_updated_at ON sessions;
CREATE TRIGGER trg_sessions_updated_at BEFORE UPDATE ON sessions FOR EACH ROW EXECUTE FUNCTION rehear_set_updated_at();

DROP TRIGGER IF EXISTS trg_templates_updated_at ON templates;
CREATE TRIGGER trg_templates_updated_at BEFORE UPDATE ON templates FOR EACH ROW EXECUTE FUNCTION rehear_set_updated_at();

DROP TRIGGER IF EXISTS trg_users_updated_at ON users;
CREATE TRIGGER trg_users_updated_at BEFORE UPDATE ON users FOR EACH ROW EXECUTE FUNCTION rehear_set_updated_at();

-- Triggers: XP award
CREATE OR REPLACE FUNCTION rehear_award_practice_xp() RETURNS TRIGGER AS $$
BEGIN
    IF NEW.state = 'completed' AND NEW.score IS NOT NULL THEN
        INSERT INTO account_xp_events (user_id, source_type, source_id, points)
        VALUES (NEW.user_id, 'practice', NEW.attempt_id, 30)
        ON CONFLICT (user_id, source_type, source_id) DO NOTHING;
    END IF;
    RETURN NEW;
END;
$$ LANGUAGE plpgsql;

DROP TRIGGER IF EXISTS xp_practice_upsert ON practice_attempts;
CREATE TRIGGER xp_practice_upsert
AFTER INSERT OR UPDATE OF state, score ON practice_attempts
FOR EACH ROW EXECUTE FUNCTION rehear_award_practice_xp();

CREATE OR REPLACE FUNCTION rehear_award_report_xp() RETURNS TRIGGER AS $$
BEGIN
    IF NEW.state = 'completed'
       AND NEW.feedback IS NOT NULL
       AND (NEW.template::jsonb ->> 'type') IN ('presentation', 'interview') THEN
        INSERT INTO account_xp_events (user_id, source_type, source_id, points)
        VALUES (NEW.user_id, 'report', NEW.session_id, 100)
        ON CONFLICT (user_id, source_type, source_id) DO NOTHING;
    END IF;
    RETURN NEW;
END;
$$ LANGUAGE plpgsql;

DROP TRIGGER IF EXISTS xp_report_upsert ON sessions;
CREATE TRIGGER xp_report_upsert
AFTER INSERT OR UPDATE OF state, feedback ON sessions
FOR EACH ROW EXECUTE FUNCTION rehear_award_report_xp();
