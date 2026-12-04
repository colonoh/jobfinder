import requests
import responses

API = "https://api.ashbyhq.com/posting-api/job-board/ashby"
from jobfinder.ashby import ingest_board, main

URL = "https://jobs.ashbyhq.com/ashby"


@responses.activate
def test_ingest_board_saves_listed_jobs(conn, now, board_json):
    responses.get(API, json=board_json)
    summary = ingest_board(URL, conn, requests.Session(), now)

    assert (summary.found, summary.added) == (3, 3)
    rows = conn.execute(
        "SELECT j.* FROM jobs j JOIN boards b ON b.id = j.board_id WHERE b.ats = 'ashby' AND b.slug = 'ashby'"
    ).fetchall()
    assert len(rows) == 3
    assert all(r["closed_at"] is None for r in rows)
    assert all(r["first_seen_at"] == r["last_seen_at"] == now.isoformat() for r in rows)
    board = conn.execute("SELECT * FROM boards WHERE ats = 'ashby' AND slug = 'ashby'").fetchone()
    assert board["url"] == URL and board["ats"] == "ashby"
    request = responses.calls[0].request
    assert request.headers["User-Agent"].startswith("jobfinder/")
    assert "includeCompensation=true" in request.url


@responses.activate
def test_ingest_empty_board(conn, now):
    responses.get(API, json={"apiVersion": "1", "jobs": []})
    summary = ingest_board(URL, conn, requests.Session(), now)
    assert summary.found == 0
    assert conn.execute("SELECT count(*) FROM jobs").fetchone()[0] == 0


@responses.activate
def test_cli_prints_summary(tmp_path, board_json, capsys):
    responses.get(API, json=board_json)
    code = main([URL, "--db", str(tmp_path / "jf.db")])
    assert code == 0
    assert capsys.readouterr().out.strip() == (
        "ashby: found=3 added=3 updated=0 unchanged=0 closed=0 reopened=0"
    )


# --- US3: failures are clear and leave saved jobs untouched ---

from datetime import timedelta

import pytest

from jobfinder.ashby import BoardNotFound, FetchFailed, UnexpectedFormat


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
def test_failures_leave_jobs_untouched(conn, now, board_json, mock, error):
    responses.get(API, json=board_json)
    ingest_board(URL, conn, requests.Session(), now)
    before = snapshot(conn)
    first_success = conn.execute("SELECT last_success_at FROM boards").fetchone()[0]

    responses.replace(responses.GET, API, **mock)
    with pytest.raises(error):
        ingest_board(URL, conn, requests.Session(), now + timedelta(days=1))

    assert snapshot(conn) == before  # nothing closed or changed (FR-008)
    board = conn.execute("SELECT * FROM boards WHERE ats = 'ashby' AND slug = 'ashby'").fetchone()
    assert board["last_error"]
    assert board["last_success_at"] == first_success
    assert board["last_attempt_at"] == (now + timedelta(days=1)).isoformat()


@responses.activate
def test_cli_continues_after_bad_url(tmp_path, board_json, capsys):
    responses.get(API, json=board_json)
    code = main(["https://example.com/x", URL, "--db", str(tmp_path / "jf.db"), "--delay", "0"])
    out, err = capsys.readouterr()
    assert code == 1
    assert err.strip() == "example.com: ERROR not a recognized Ashby job board URL"
    assert out.startswith("ashby: found=3 added=3")


@responses.activate
def test_cli_reports_missing_board(tmp_path, capsys):
    responses.get("https://api.ashbyhq.com/posting-api/job-board/nosuchco", status=404)
    code = main(["https://jobs.ashbyhq.com/nosuchco", "--db", str(tmp_path / "jf.db")])
    assert code == 1
    assert capsys.readouterr().err.strip() == "nosuchco: ERROR board not found (HTTP 404)"


@responses.activate
def test_unknown_board_404_saves_nothing(conn, now):
    responses.get(API, status=404)
    with pytest.raises(BoardNotFound):
        ingest_board(URL, conn, requests.Session(), now)
    assert conn.execute("SELECT count(*) FROM boards").fetchone()[0] == 0
