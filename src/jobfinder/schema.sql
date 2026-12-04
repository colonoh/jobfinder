-- jobfinder storage contract, schema version 1.
-- Consumers (frontend, other ATS components) may rely on these tables/columns.
-- Any breaking change MUST bump user_version and be noted in data-model.md.

PRAGMA user_version = 1;

CREATE TABLE IF NOT EXISTS boards (
    slug            TEXT PRIMARY KEY,
    ats             TEXT NOT NULL,
    url             TEXT NOT NULL,
    last_attempt_at TEXT NOT NULL,
    last_success_at TEXT,
    last_error      TEXT
);

CREATE TABLE IF NOT EXISTS jobs (
    id              INTEGER PRIMARY KEY,
    board_slug      TEXT NOT NULL REFERENCES boards(slug),
    ashby_id        TEXT NOT NULL,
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
    first_seen_at   TEXT NOT NULL,
    last_seen_at    TEXT NOT NULL,
    closed_at       TEXT,                        -- NULL = open
    UNIQUE (board_slug, ashby_id)
);

CREATE INDEX IF NOT EXISTS jobs_open ON jobs (board_slug) WHERE closed_at IS NULL;
