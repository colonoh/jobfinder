"""Opt-in checks against the real Ashby, Greenhouse and Lever APIs (SC-001, SC-002). Run with: uv run pytest -m live"""

import json
import random
import time
from datetime import UTC, datetime

import pytest
import requests

from jobfinder import ashby, db, greenhouse, lever

# Known public boards, all confirmed live on 2026-12-04.
ASHBY_BOARDS = ["ashby", "openai", "notion", "ramp", "linear"]  # 31–884 jobs each
GREENHOUSE_BOARDS = ["stripe", "anthropic", "gitlab", "figma", "discord"]  # 32–761 jobs each
LEVER_BOARDS = ["palantir", "zoox", "spotify", "matchgroup", "ro"]  # 56–302 jobs each (2026-12-06)


def saved_jobs(conn):
    return {r["ats_job_id"]: r for r in conn.execute("SELECT * FROM jobs WHERE closed_at IS NULL")}


@pytest.mark.live
@pytest.mark.parametrize("slug", ASHBY_BOARDS)
def test_live_ashby_board_counts_match(slug, tmp_path):
    session = requests.Session()
    conn = db.connect(tmp_path / "jf.db")

    summary = ashby.ingest_board(f"https://jobs.ashbyhq.com/{slug}", conn, session, datetime.now(UTC))
    time.sleep(1)  # stay polite between requests (FR-012)
    listed = len(ashby.parse_board(ashby.fetch_board(slug, session)))
    time.sleep(1)

    assert summary.found > 0
    assert summary.found == summary.added
    assert len(saved_jobs(conn)) == listed


@pytest.mark.live
@pytest.mark.parametrize("slug", GREENHOUSE_BOARDS)
def test_live_greenhouse_board_matches(slug, tmp_path):
    session = requests.Session()
    conn = db.connect(tmp_path / "jf.db")

    summary = greenhouse.ingest_board(f"https://job-boards.greenhouse.io/{slug}", conn, session, datetime.now(UTC))
    time.sleep(1)  # stay polite between requests (FR-014)
    fresh = greenhouse.parse_board(greenhouse.fetch_board(slug, session))
    time.sleep(1)

    assert summary.found > 0
    assert summary.found == summary.added
    saved = saved_jobs(conn)
    assert len(saved) == len(fresh)  # SC-001

    # SC-002: 4 random jobs per board (20 across the 5 boards) match the fresh listing
    for job in random.sample(fresh, min(4, len(fresh))):
        row = saved[str(job.id)]
        assert row["title"] == job.title
        assert row["job_url"] == job.absolute_url
        if job.location:
            assert job.location.name in json.loads(row["locations"])


@pytest.mark.live
@pytest.mark.parametrize("slug", LEVER_BOARDS)
def test_live_lever_board_matches(slug, tmp_path):
    session = requests.Session()
    conn = db.connect(tmp_path / "jf.db")

    summary = lever.ingest_board(f"https://jobs.lever.co/{slug}", conn, session, datetime.now(UTC))
    time.sleep(1)  # Lever asks for Crawl-delay: 1 (FR-014)
    fresh = lever.parse_board(lever.fetch_board(slug, session))
    time.sleep(1)

    assert summary.found > 0
    assert summary.found == summary.added
    saved = saved_jobs(conn)
    assert len(saved) == len(fresh)  # SC-001

    # SC-002: 4 random jobs per board (20 across the 5 boards) match the fresh listing
    for posting in random.sample(fresh, min(4, len(fresh))):
        row = saved[posting.id]
        assert row["title"] == posting.text
        assert row["job_url"] == posting.hostedUrl
        if posting.categories.location:
            assert posting.categories.location in json.loads(row["locations"])
