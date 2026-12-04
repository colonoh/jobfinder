from jobfinder import db


def test_connect_creates_schema(tmp_path):
    path = tmp_path / "sub" / "jf.db"
    conn = db.connect(path)
    tables = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    assert {"boards", "jobs"} <= tables
    assert conn.execute("PRAGMA user_version").fetchone()[0] == 1
    conn.close()
    db.connect(path).close()  # second open is a no-op


def test_no_description_column(tmp_path):
    conn = db.connect(tmp_path / "jf.db")
    columns = [r["name"] for r in conn.execute("PRAGMA table_info(jobs)")]
    assert not any("description" in c for c in columns)


# --- US2: re-runs, close/reopen, atomicity, concurrency ---

import threading
from datetime import timedelta

import pytest


def make_row(ashby_id, title="Engineer"):
    return {"ashby_id": ashby_id, "title": title, "locations": '["Remote"]', "job_url": f"https://x/{ashby_id}"}


def job(conn, ashby_id, board="b"):
    return conn.execute("SELECT * FROM jobs WHERE board_slug = ? AND ashby_id = ?", (board, ashby_id)).fetchone()


def test_rerun_is_idempotent(conn, now):
    rows = [make_row("1"), make_row("2")]
    db.apply_board(conn, "b", "u", rows, now)
    counts = db.apply_board(conn, "b", "u", rows, now + timedelta(days=1))
    assert counts == {"found": 2, "added": 0, "updated": 0, "unchanged": 2, "closed": 0, "reopened": 0}
    assert conn.execute("SELECT count(*) FROM jobs").fetchone()[0] == 2


def test_changed_job_updated_in_place(conn, now):
    db.apply_board(conn, "b", "u", [make_row("1")], now)
    before = job(conn, "1")
    later = now + timedelta(days=1)
    counts = db.apply_board(conn, "b", "u", [make_row("1", title="Senior Engineer")], later)
    after = job(conn, "1")
    assert counts["updated"] == 1
    assert after["title"] == "Senior Engineer"
    assert after["id"] == before["id"]
    assert after["first_seen_at"] == now.isoformat()
    assert after["last_seen_at"] == later.isoformat()


def test_missing_job_closed_then_reopened(conn, now):
    db.apply_board(conn, "b", "u", [make_row("1"), make_row("2")], now)
    t2, t3 = now + timedelta(days=1), now + timedelta(days=2)

    counts = db.apply_board(conn, "b", "u", [make_row("1")], t2)
    assert counts["closed"] == 1
    assert job(conn, "2")["closed_at"] == t2.isoformat()

    counts = db.apply_board(conn, "b", "u", [make_row("1"), make_row("2")], t3)
    assert counts["reopened"] == 1
    assert job(conn, "2")["closed_at"] is None


def test_other_boards_never_closed(conn, now):
    db.apply_board(conn, "a", "u", [make_row("1")], now)
    db.apply_board(conn, "b", "u", [], now)
    assert job(conn, "1", board="a")["closed_at"] is None


def test_failed_apply_changes_nothing(conn, now):
    db.apply_board(conn, "b", "u", [make_row("1")], now)
    snapshot = [tuple(r) for r in conn.execute("SELECT * FROM jobs ORDER BY id")]
    bad = {"ashby_id": "2", "title": None, "locations": "[]", "job_url": "x"}  # title is NOT NULL
    with pytest.raises(Exception):
        db.apply_board(conn, "b", "u", [make_row("3"), bad], now + timedelta(days=1))
    assert [tuple(r) for r in conn.execute("SELECT * FROM jobs ORDER BY id")] == snapshot


def test_concurrent_runs_no_duplicates(tmp_path, now):
    path = tmp_path / "jf.db"
    db.connect(path).close()
    rows = [make_row(str(i)) for i in range(50)]
    errors = []

    def run():
        try:
            c = db.connect(path)
            db.apply_board(c, "b", "u", rows, now)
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
