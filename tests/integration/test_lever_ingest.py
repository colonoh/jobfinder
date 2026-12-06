import json
from pathlib import Path

import pytest
import requests
import responses

from jobfinder import ashby, greenhouse
from jobfinder.lever import ingest_board, main

API = "https://api.lever.co/v0/postings/zoox"
FIXTURES = Path(__file__).parents[1] / "fixtures"


@pytest.fixture
def lv_json():
    return json.loads((FIXTURES / "lever_board.json").read_text())


@pytest.fixture
def url(lv_json):
    return f"https://jobs.lever.co/zoox/{lv_json[0]['id']}/apply"


def board(conn, slug="zoox", ats="lever"):
    return conn.execute("SELECT * FROM boards WHERE ats = ? AND slug = ?", (ats, slug)).fetchone()


def jobs_of(conn, slug="zoox", ats="lever"):
    return conn.execute(
        "SELECT j.* FROM jobs j JOIN boards b ON b.id = j.board_id WHERE b.ats = ? AND b.slug = ? ORDER BY j.id",
        (ats, slug),
    ).fetchall()


@responses.activate
def test_ingest_board_saves_postings(conn, now, lv_json, url):
    responses.get(API, json=lv_json)
    summary = ingest_board(url, conn, requests.Session(), now)

    assert (summary.slug, summary.found, summary.added) == ("zoox", 3, 3)
    assert board(conn)["url"] == "https://jobs.lever.co/zoox"
    assert len(jobs_of(conn)) == 3
    request = responses.calls[0].request
    assert request.headers["User-Agent"].startswith("jobfinder/")
    assert "mode=json" in request.url


@responses.activate
def test_ingest_empty_board(conn, now, url):
    responses.get(API, json=[])
    assert ingest_board(url, conn, requests.Session(), now).found == 0
    assert conn.execute("SELECT count(*) FROM jobs").fetchone()[0] == 0


@responses.activate
def test_three_ats_in_one_database(conn, now, lv_json, url, board_json):
    gh = json.loads((FIXTURES / "greenhouse_board.json").read_text())
    responses.get(API, json=lv_json)
    responses.get("https://api.ashbyhq.com/posting-api/job-board/ashby", json=board_json)
    responses.get("https://boards-api.greenhouse.io/v1/boards/discord/jobs", json=gh)
    ingest_board(url, conn, requests.Session(), now)
    ashby.ingest_board("https://jobs.ashbyhq.com/ashby", conn, requests.Session(), now)
    greenhouse.ingest_board("https://job-boards.greenhouse.io/discord", conn, requests.Session(), now)

    by_ats = dict(
        conn.execute("SELECT b.ats, count(*) FROM jobs j JOIN boards b ON b.id = j.board_id GROUP BY b.ats").fetchall()
    )
    assert by_ats == {"ashby": 3, "greenhouse": 3, "lever": 3}


@responses.activate
def test_cli_prints_summary(tmp_path, lv_json, url, capsys):
    responses.get(API, json=lv_json)
    assert main([url, "--db", str(tmp_path / "jf.db")]) == 0
    assert capsys.readouterr().out.strip() == "zoox: found=3 added=3 updated=0 unchanged=0 closed=0 reopened=0"


# --- US2: re-runs keep data current; an Ashby board with the same slug is never touched (SC-007) ---

import copy
from datetime import timedelta


def ingest(conn, payload, when, url):
    responses.replace(responses.GET, API, json=payload)
    return ingest_board(url, conn, requests.Session(), when)


def lever_job(conn, ats_job_id):
    return conn.execute(
        "SELECT j.* FROM jobs j JOIN boards b ON b.id = j.board_id WHERE b.ats = 'lever' AND j.ats_job_id = ?",
        (ats_job_id,),
    ).fetchone()


@responses.activate
def test_rerun_lifecycle(conn, now, lv_json, url, board_json):
    responses.get("https://api.ashbyhq.com/posting-api/job-board/zoox", json=board_json)
    ashby.ingest_board("https://jobs.ashbyhq.com/zoox", conn, requests.Session(), now)
    ashby_before = [tuple(r) for r in jobs_of(conn, "zoox", "ashby")]
    responses.get(API, json=lv_json)
    first = lv_json[0]["id"]

    assert ingest(conn, lv_json, now, url).added == 3
    s2 = ingest(conn, lv_json, now + timedelta(days=1), url)
    assert (s2.added, s2.unchanged) == (0, 3)

    before = lever_job(conn, first)
    retitled = copy.deepcopy(lv_json)
    retitled[0]["text"] = "Retitled"
    t3 = now + timedelta(days=2)
    assert ingest(conn, retitled, t3, url).updated == 1
    after = lever_job(conn, first)
    assert (after["id"], after["first_seen_at"]) == (before["id"], before["first_seen_at"])
    assert after["last_seen_at"] == t3.isoformat()

    t4 = now + timedelta(days=3)
    assert ingest(conn, lv_json[1:], t4, url).closed == 1
    assert lever_job(conn, first)["closed_at"] == t4.isoformat()

    assert ingest(conn, lv_json, now + timedelta(days=4), url).reopened == 1
    assert lever_job(conn, first)["closed_at"] is None

    assert [tuple(r) for r in jobs_of(conn, "zoox", "ashby")] == ashby_before


# --- US3: failures are clear and leave saved data untouched ---

from jobfinder.lever import BoardNotFound, FetchFailed, UnexpectedFormat


def snapshot(conn):
    return [tuple(r) for r in conn.execute("SELECT * FROM jobs ORDER BY id")]


@pytest.mark.parametrize(
    "mock, error",
    [
        (dict(status=404), BoardNotFound),
        (dict(body=requests.ConnectionError("network down")), FetchFailed),
        (dict(status=500), FetchFailed),
        (dict(json={"ok": False}), UnexpectedFormat),
        (dict(body="not json"), UnexpectedFormat),
    ],
)
@responses.activate
def test_failures_leave_jobs_untouched(conn, now, lv_json, url, mock, error):
    responses.get(API, json=lv_json)
    ingest_board(url, conn, requests.Session(), now)
    before = snapshot(conn)
    first_success = board(conn)["last_success_at"]

    later = now + timedelta(days=1)
    responses.replace(responses.GET, API, **mock)
    with pytest.raises(error):
        ingest_board(url, conn, requests.Session(), later)

    assert snapshot(conn) == before
    b = board(conn)
    assert b["last_error"]
    assert b["last_success_at"] == first_success
    assert b["last_attempt_at"] == later.isoformat()


@responses.activate
def test_unknown_board_404_saves_nothing(conn, now, url):
    responses.get(API, status=404)
    with pytest.raises(BoardNotFound):
        ingest_board(url, conn, requests.Session(), now)
    assert conn.execute("SELECT count(*) FROM boards").fetchone()[0] == 0


@responses.activate
def test_cli_continues_after_non_lever_url(tmp_path, lv_json, url, capsys):
    responses.get(API, json=lv_json)
    code = main(["https://job-boards.greenhouse.io/discord", url, "--db", str(tmp_path / "jf.db"), "--delay", "0"])
    out, err = capsys.readouterr()
    assert code == 1
    assert err.strip() == "job-boards.greenhouse.io: ERROR not a recognized Lever job board URL"
    assert out.startswith("zoox: found=3 added=3")


@responses.activate
def test_cli_wrong_case_slug_is_not_found(tmp_path, capsys):
    responses.get("https://api.lever.co/v0/postings/RO", status=404)
    assert main(["https://jobs.lever.co/RO", "--db", str(tmp_path / "jf.db")]) == 1
    assert capsys.readouterr().err.strip() == "RO: ERROR board not found (HTTP 404)"
