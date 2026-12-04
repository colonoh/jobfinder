-- jobfinder storage contract, schema version 2. This file is the single source of truth.
-- Consumers (frontend, ATS components) may rely on these tables/columns; see
-- specs/003-greenhouse-job-ingest/data-model.md. Any breaking change MUST bump user_version.

PRAGMA user_version = 2;

CREATE TABLE IF NOT EXISTS boards (
    id              INTEGER PRIMARY KEY,
    ats             TEXT NOT NULL,               -- 'ashby' | 'greenhouse'
    slug            TEXT NOT NULL,
    url             TEXT NOT NULL,
    last_attempt_at TEXT NOT NULL,
    last_success_at TEXT,
    last_error      TEXT,
    UNIQUE (ats, slug)
);

CREATE TABLE IF NOT EXISTS jobs (
    id              INTEGER PRIMARY KEY,
    board_id        INTEGER NOT NULL REFERENCES boards(id),
    ats_job_id      TEXT NOT NULL,
    title           TEXT NOT NULL,
    department      TEXT,
    team            TEXT,
    locations       TEXT NOT NULL DEFAULT '[]',  -- JSON array of strings
    workplace_type  TEXT,
    is_remote       INTEGER,
    employment_type TEXT,
    compensation    TEXT,
    job_url         TEXT NOT NULL,
    apply_url       TEXT,
    published_at    TEXT,
    updated_at      TEXT,
    first_seen_at   TEXT NOT NULL,
    last_seen_at    TEXT NOT NULL,
    closed_at       TEXT,                        -- NULL = open
    UNIQUE (board_id, ats_job_id)
);

CREATE INDEX IF NOT EXISTS jobs_open ON jobs (board_id) WHERE closed_at IS NULL;
