import sqlite3
import threading
from datetime import timedelta

import pytest

from jobfinder import db


def test_connect_creates_schema(tmp_path):
    path = tmp_path / "sub" / "jf.db"
    conn = db.connect(path)
    tables = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    assert {"boards", "jobs"} <= tables
    assert conn.execute("PRAGMA user_version").fetchone()[0] == 2
    conn.close()
    db.connect(path).close()  # second open is a no-op


def test_no_description_column(tmp_path):
    conn = db.connect(tmp_path / "jf.db")
    columns = [r["name"] for r in conn.execute("PRAGMA table_info(jobs)")]
    assert not any("description" in c for c in columns)


# --- Older / newer databases (FR-015, SC-006) ---


def test_v1_database_refused_and_left_unchanged(tmp_path):
    path = tmp_path / "v1.db"
    raw = sqlite3.connect(path)
    raw.executescript("PRAGMA user_version = 1; CREATE TABLE dummy (x); INSERT INTO dummy VALUES (1);")
    raw.close()

    with pytest.raises(RuntimeError, match="delete it and re-run collection"):
        db.connect(path)

    raw = sqlite3.connect(path)
    assert raw.execute("PRAGMA user_version").fetchone()[0] == 1
    assert raw.execute("SELECT x FROM dummy").fetchall() == [(1,)]


def test_newer_database_refused(tmp_path):
    path = tmp_path / "v3.db"
    sqlite3.connect(path).execute("PRAGMA user_version = 3")
    with pytest.raises(RuntimeError):
        db.connect(path)


# --- Shared lifecycle: re-runs, close/reopen, atomicity, concurrency ---


def make_row(ats_job_id, title="Engineer"):
    return {"ats_job_id": ats_job_id, "title": title, "locations": '["Remote"]', "job_url": f"https://x/{ats_job_id}"}


def job(conn, ats_job_id, slug="b", ats="ashby"):
    return conn.execute(
        """SELECT j.* FROM jobs j JOIN boards b ON b.id = j.board_id
           WHERE b.ats = ? AND b.slug = ? AND j.ats_job_id = ?""",
        (ats, slug, ats_job_id),
    ).fetchone()


def test_rerun_is_idempotent(conn, now):
    rows = [make_row("1"), make_row("2")]
    db.apply_board(conn, "ashby", "b", "u", rows, now)
    summary = db.apply_board(conn, "ashby", "b", "u", rows, now + timedelta(days=1))
    assert summary == db.RunSummary("b", found=2, added=0, updated=0, unchanged=2, closed=0, reopened=0)
    assert conn.execute("SELECT count(*) FROM jobs").fetchone()[0] == 2


def test_changed_job_updated_in_place(conn, now):
    db.apply_board(conn, "ashby", "b", "u", [make_row("1")], now)
    before = job(conn, "1")
    later = now + timedelta(days=1)
    summary = db.apply_board(conn, "ashby", "b", "u", [make_row("1", title="Senior Engineer")], later)
    after = job(conn, "1")
    assert summary.updated == 1
    assert after["title"] == "Senior Engineer"
    assert after["id"] == before["id"]
    assert after["first_seen_at"] == now.isoformat()
    assert after["last_seen_at"] == later.isoformat()


def test_missing_job_closed_then_reopened(conn, now):
    db.apply_board(conn, "ashby", "b", "u", [make_row("1"), make_row("2")], now)
    t2, t3 = now + timedelta(days=1), now + timedelta(days=2)

    summary = db.apply_board(conn, "ashby", "b", "u", [make_row("1")], t2)
    assert summary.closed == 1
    assert job(conn, "2")["closed_at"] == t2.isoformat()

    summary = db.apply_board(conn, "ashby", "b", "u", [make_row("1"), make_row("2")], t3)
    assert summary.reopened == 1
    assert job(conn, "2")["closed_at"] is None


def test_other_boards_never_closed(conn, now):
    db.apply_board(conn, "ashby", "a", "u", [make_row("1")], now)
    db.apply_board(conn, "ashby", "b", "u", [], now)
    assert job(conn, "1", slug="a")["closed_at"] is None


def test_same_slug_on_two_ats_stays_separate(conn, now):
    db.apply_board(conn, "ashby", "acme", "u1", [make_row("1"), make_row("2")], now)
    summary = db.apply_board(conn, "greenhouse", "acme", "u2", [make_row("1")], now + timedelta(days=1))

    assert summary.added == 1 and summary.closed == 0
    assert job(conn, "1", "acme", "ashby")["closed_at"] is None
    assert job(conn, "2", "acme", "ashby")["closed_at"] is None
    assert conn.execute("SELECT count(*) FROM boards").fetchone()[0] == 2
    assert conn.execute("SELECT count(*) FROM jobs").fetchone()[0] == 3


def test_failed_apply_changes_nothing(conn, now):
    db.apply_board(conn, "ashby", "b", "u", [make_row("1")], now)
    snapshot = [tuple(r) for r in conn.execute("SELECT * FROM jobs ORDER BY id")]
    bad = {"ats_job_id": "2", "title": None, "locations": "[]", "job_url": "x"}  # title is NOT NULL
    with pytest.raises(Exception):
        db.apply_board(conn, "ashby", "b", "u", [make_row("3"), bad], now + timedelta(days=1))
    assert [tuple(r) for r in conn.execute("SELECT * FROM jobs ORDER BY id")] == snapshot


def test_concurrent_runs_no_duplicates(tmp_path, now):
    path = tmp_path / "jf.db"
    db.connect(path).close()
    rows = [make_row(str(i)) for i in range(50)]
    errors = []

    def run():
        try:
            c = db.connect(path)
            db.apply_board(c, "ashby", "b", "u", rows, now)
            c.close()
        except Exception as e:  # surfaced below
            errors.append(e)

    threads = [threading.Thread(target=run) for _ in range(2)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert not errors
    c = db.connect(path)
    assert c.execute("SELECT count(*) FROM jobs").fetchone()[0] == 50
