import json
from pathlib import Path

import pytest
import requests
import responses

from jobfinder import ashby
from jobfinder.greenhouse import ingest_board, main

API = "https://boards-api.greenhouse.io/v1/boards/discord/jobs"
URL = "https://boards.greenhouse.io/discord"
FIXTURES = Path(__file__).parents[1] / "fixtures"


@pytest.fixture
def gh_json():
    return json.loads((FIXTURES / "greenhouse_board.json").read_text())


def board(conn, slug="discord", ats="greenhouse"):
    return conn.execute("SELECT * FROM boards WHERE ats = ? AND slug = ?", (ats, slug)).fetchone()


def open_jobs(conn, slug="discord", ats="greenhouse"):
    return conn.execute(
        """SELECT j.* FROM jobs j JOIN boards b ON b.id = j.board_id
           WHERE b.ats = ? AND b.slug = ? AND j.closed_at IS NULL""",
        (ats, slug),
    ).fetchall()


@responses.activate
def test_ingest_board_saves_jobs(conn, now, gh_json):
    responses.get(API, json=gh_json)
    summary = ingest_board(URL, conn, requests.Session(), now)

    assert (summary.slug, summary.found, summary.added) == ("discord", 3, 3)
    assert board(conn)["url"] == "https://job-boards.greenhouse.io/discord"
    assert len(open_jobs(conn)) == 3
    request = responses.calls[0].request
    assert request.headers["User-Agent"].startswith("jobfinder/")
    assert "content=true" in request.url


@responses.activate
def test_ingest_empty_board(conn, now):
    responses.get(API, json={"jobs": [], "meta": {"total": 0}})
    assert ingest_board(URL, conn, requests.Session(), now).found == 0
    assert conn.execute("SELECT count(*) FROM jobs").fetchone()[0] == 0


@responses.activate
def test_mixed_ats_in_one_database(conn, now, gh_json, board_json):
    responses.get(API, json=gh_json)
    responses.get("https://api.ashbyhq.com/posting-api/job-board/ashby", json=board_json)
    ingest_board(URL, conn, requests.Session(), now)
    ashby.ingest_board("https://jobs.ashbyhq.com/ashby", conn, requests.Session(), now)

    by_ats = dict(
        conn.execute("SELECT b.ats, count(*) FROM jobs j JOIN boards b ON b.id = j.board_id GROUP BY b.ats").fetchall()
    )
    assert by_ats == {"ashby": 3, "greenhouse": 3}


@responses.activate
def test_cli_prints_summary(tmp_path, gh_json, capsys):
    responses.get(API, json=gh_json)
    assert main([URL, "--db", str(tmp_path / "jf.db")]) == 0
    assert capsys.readouterr().out.strip() == "discord: found=3 added=3 updated=0 unchanged=0 closed=0 reopened=0"


# --- US2: re-runs keep data current; same slug on Ashby untouched (SC-007) ---

import copy
from datetime import timedelta


def ingest(conn, payload, when):
    responses.replace(responses.GET, API, json=payload)
    return ingest_board(URL, conn, requests.Session(), when)


def gh_job(conn, ats_job_id):
    return conn.execute(
        """SELECT j.* FROM jobs j JOIN boards b ON b.id = j.board_id
           WHERE b.ats = 'greenhouse' AND j.ats_job_id = ?""",
        (str(ats_job_id),),
    ).fetchone()


@responses.activate
def test_rerun_lifecycle(conn, now, gh_json, board_json):
    # An Ashby board that happens to share the slug "discord"
    responses.get("https://api.ashbyhq.com/posting-api/job-board/discord", json=board_json)
    ashby.ingest_board("https://jobs.ashbyhq.com/discord", conn, requests.Session(), now)
    ashby_before = [tuple(r) for r in open_jobs(conn, "discord", "ashby")]
    responses.get(API, json=gh_json)
    first_id = gh_json["jobs"][0]["id"]

    s1 = ingest(conn, gh_json, now)
    assert s1.added == 3

    s2 = ingest(conn, gh_json, now + timedelta(days=1))
    assert (s2.added, s2.unchanged) == (0, 3)
    assert len(open_jobs(conn)) == 3

    before = gh_job(conn, first_id)
    retitled = copy.deepcopy(gh_json)
    retitled["jobs"][0]["title"] = "Retitled"
    t3 = now + timedelta(days=2)
    assert ingest(conn, retitled, t3).updated == 1
    after = gh_job(conn, first_id)
    assert (after["id"], after["first_seen_at"]) == (before["id"], before["first_seen_at"])
    assert after["last_seen_at"] == t3.isoformat()

    removed = copy.deepcopy(gh_json)
    removed["jobs"] = removed["jobs"][1:]
    t4 = now + timedelta(days=3)
    assert ingest(conn, removed, t4).closed == 1
    assert gh_job(conn, first_id)["closed_at"] == t4.isoformat()

    assert ingest(conn, gh_json, now + timedelta(days=4)).reopened == 1
    assert gh_job(conn, first_id)["closed_at"] is None

    assert [tuple(r) for r in open_jobs(conn, "discord", "ashby")] == ashby_before


# --- US3: failures are clear and leave saved data untouched ---

from jobfinder.greenhouse import BoardNotFound, FetchFailed, UnexpectedFormat


def snapshot(conn):
    return [tuple(r) for r in conn.execute("SELECT * FROM jobs ORDER BY id")]


@pytest.mark.parametrize(
    "mock, error",
    [
        (dict(status=404), BoardNotFound),
        (dict(body=requests.ConnectionError("network down")), FetchFailed),
        (dict(status=500), FetchFailed),
        (dict(json={"jobs": "oops"}), UnexpectedFormat),
        (dict(body="not json"), UnexpectedFormat),
    ],
)
@responses.activate
def test_failures_leave_jobs_untouched(conn, now, gh_json, mock, error):
    responses.get(API, json=gh_json)
    ingest_board(URL, conn, requests.Session(), now)
    before = snapshot(conn)
    first_success = board(conn)["last_success_at"]

    later = now + timedelta(days=1)
    responses.replace(responses.GET, API, **mock)
    with pytest.raises(error):
        ingest_board(URL, conn, requests.Session(), later)

    assert snapshot(conn) == before
    b = board(conn)
    assert b["last_error"]
    assert b["last_success_at"] == first_success
    assert b["last_attempt_at"] == later.isoformat()


@responses.activate
def test_unknown_board_404_saves_nothing(conn, now):
    responses.get(API, status=404)
    with pytest.raises(BoardNotFound):
        ingest_board(URL, conn, requests.Session(), now)
    assert conn.execute("SELECT count(*) FROM boards").fetchone()[0] == 0


@responses.activate
def test_cli_continues_after_non_greenhouse_url(tmp_path, gh_json, capsys):
    responses.get(API, json=gh_json)
    code = main(["https://jobs.ashbyhq.com/linear", URL, "--db", str(tmp_path / "jf.db"), "--delay", "0"])
    out, err = capsys.readouterr()
    assert code == 1
    assert err.strip() == "jobs.ashbyhq.com: ERROR not a recognized Greenhouse job board URL"
    assert out.startswith("discord: found=3 added=3")


@responses.activate
def test_cli_reports_missing_board(tmp_path, capsys):
    responses.get("https://boards-api.greenhouse.io/v1/boards/nosuchco/jobs", status=404)
    code = main(["https://job-boards.greenhouse.io/nosuchco", "--db", str(tmp_path / "jf.db")])
    assert code == 1
    assert capsys.readouterr().err.strip() == "nosuchco: ERROR board not found (HTTP 404)"


def test_cli_refuses_v1_database_cleanly(tmp_path, capsys):
    import sqlite3

    path = tmp_path / "v1.db"
    sqlite3.connect(path).execute("PRAGMA user_version = 1")
    assert main([URL, "--db", str(path)]) == 1
    assert "ERROR database is schema v1; delete it and re-run collection" in capsys.readouterr().err
