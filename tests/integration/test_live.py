"""Opt-in checks against the real Ashby API (SC-001). Run with: uv run pytest -m live"""

import time
from datetime import UTC, datetime

import pytest
import requests

from jobfinder import db
from jobfinder.ashby import fetch_board, ingest_board, parse_board

# Known public Ashby boards, all confirmed live on 2026-12-04 (31–884 jobs each).
BOARDS = ["ashby", "openai", "notion", "ramp", "linear"]


@pytest.mark.live
@pytest.mark.parametrize("slug", BOARDS)
def test_live_board_counts_match(slug, tmp_path):
    session = requests.Session()
    conn = db.connect(tmp_path / "jf.db")

    summary = ingest_board(f"https://jobs.ashbyhq.com/{slug}", conn, session, datetime.now(UTC))
    time.sleep(1)  # stay polite between requests (FR-012)
    listed = len(parse_board(fetch_board(slug, session)))
    time.sleep(1)

    assert summary.found > 0
    assert summary.found == summary.added
    open_jobs = conn.execute("SELECT count(*) FROM jobs WHERE closed_at IS NULL").fetchone()[0]
    assert open_jobs == listed
