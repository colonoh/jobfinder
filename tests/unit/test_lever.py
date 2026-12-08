import copy
import json
from datetime import UTC, datetime
from pathlib import Path

import pytest

from jobfinder.lever import parse_board, parse_board_url, to_job_row


@pytest.fixture
def lv_json():
    return json.loads((Path(__file__).parents[1] / "fixtures" / "lever_board.json").read_text())


@pytest.mark.parametrize(
    "url",
    [
        "https://jobs.lever.co/ro",
        "http://jobs.lever.co/ro/",
        "https://jobs.lever.co/ro/0b2e5a1c-1111-2222-3333-444455556666",
        "https://jobs.lever.co/ro/0b2e5a1c-1111-2222-3333-444455556666/apply",
        "https://jobs.lever.co/ro?lever-source=x",
    ],
)
def test_parse_board_url_forms(url):
    assert parse_board_url(url) == "ro"


def test_parse_board_url_keeps_case():
    assert parse_board_url("https://jobs.lever.co/MatchGroup") == "MatchGroup"


def test_parse_board_returns_all_postings(lv_json):
    assert len(parse_board(lv_json)) == 3


def test_onsite_job_with_salary_and_several_locations(lv_json):
    source = lv_json[0]
    row = to_job_row(parse_board(lv_json)[0])
    assert json.loads(row["locations"]) == ["Foster City, CA", "Boston, MA"]  # de-duplicated, primary first
    assert row["workplace_type"] == "OnSite"
    s = source["salaryRange"]
    assert row["compensation"] == f"{s['currency']} {s['min']:,} – {s['max']:,} ({s['interval']})"
    assert row["team"] == source["categories"]["team"]
    assert row["department"] == source["categories"]["department"]
    assert row["employment_type"] == source["categories"]["commitment"]


def test_compensation_without_interval_has_no_parentheses(lv_json):
    data = copy.deepcopy(lv_json)
    del data[0]["salaryRange"]["interval"]
    assert to_job_row(parse_board(data)[0])["compensation"] == "USD 324,000 – 389,000"


def test_compensation_needs_currency(lv_json):
    data = copy.deepcopy(lv_json)
    del data[0]["salaryRange"]["currency"]
    assert to_job_row(parse_board(data)[0])["compensation"] is None


def test_unspecified_and_missing_fields_are_none(lv_json):
    row = to_job_row(parse_board(lv_json)[1])
    for column in ("workplace_type", "team", "employment_type", "compensation", "published_at"):
        assert row[column] is None


def test_hybrid_maps_to_canonical_value(lv_json):
    assert to_job_row(parse_board(lv_json)[2])["workplace_type"] == "Hybrid"


def test_common_fields(lv_json):
    for source, posting in zip(lv_json, parse_board(lv_json)):
        row = to_job_row(posting)
        assert row["ats_job_id"] == source["id"]
        assert row["title"] == source["text"]
        assert row["job_url"] == source["hostedUrl"]
        assert row["apply_url"] == source["applyUrl"]
        assert row.get("is_remote") is None and row.get("updated_at") is None
        if "createdAt" in source:
            assert row["published_at"] == datetime.fromtimestamp(source["createdAt"] / 1000, UTC).isoformat()


def test_no_long_form_text_in_rows(lv_json):
    for posting in parse_board(lv_json):
        assert "DESCRIPTION-PLACEHOLDER" not in json.dumps(to_job_row(posting))


# --- US3: invalid input ---

from jobfinder.lever import InvalidBoardUrl, UnexpectedFormat


@pytest.mark.parametrize(
    "url",
    [
        "https://job-boards.greenhouse.io/discord",
        "https://jobs.eu.lever.co/x",
        "https://jobs.lever.co/",
        "https://example.com/careers",
    ],
)
def test_parse_board_url_rejects(url):
    with pytest.raises(InvalidBoardUrl):
        parse_board_url(url)


@pytest.mark.parametrize(
    "data",
    [
        {"ok": False},
        [{"text": "No id", "hostedUrl": "x"}],
        [{"id": "a", "text": "t", "hostedUrl": "x", "createdAt": "yesterday"}],
        "oops",
    ],
)
def test_parse_board_rejects_unexpected_format(data):
    with pytest.raises(UnexpectedFormat):
        parse_board(data)
