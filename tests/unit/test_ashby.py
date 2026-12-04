import json

import pytest

from jobfinder.ashby import parse_board, parse_board_url, to_job_row


@pytest.mark.parametrize(
    "url",
    [
        "https://jobs.ashbyhq.com/Ashby",
        "http://jobs.ashbyhq.com/ashby/",
        "https://jobs.ashbyhq.com/ashby?utm=x",
        "https://jobs.ashbyhq.com/ashby/7458d4e9-da2e-47bd-98cb-adfda43d42b2",
    ],
)
def test_parse_board_url_variants(url):
    assert parse_board_url(url) == "ashby"


def test_parse_board_skips_unlisted(board_json):
    postings = parse_board(board_json)
    assert len(postings) == 3
    assert all(p.isListed is not False for p in postings)


def test_to_job_row_locations_deduplicated_primary_first(board_json):
    row = to_job_row(parse_board(board_json)[0])
    assert json.loads(row["locations"]) == ["Remote - European Union", "Spain", "Italy", "Germany"]


def test_to_job_row_absent_fields_are_none(board_json):
    row = to_job_row(parse_board(board_json)[1])
    for column in ("department", "team", "compensation", "apply_url", "published_at"):
        assert row[column] is None


def test_to_job_row_maps_listing_fields(board_json):
    source = board_json["jobs"][0]
    row = to_job_row(parse_board(board_json)[0])
    assert row["ats_job_id"] == source["id"]
    assert row["title"] == source["title"]
    assert row["job_url"] == source["jobUrl"]
    assert row["workplace_type"] == source["workplaceType"]
    assert row["is_remote"] == 1
    assert row["compensation"] == source["compensation"]["compensationTierSummary"]


def test_no_description_text_in_rows(board_json):
    for posting in parse_board(board_json):
        assert "DESCRIPTION-PLACEHOLDER" not in json.dumps(to_job_row(posting))


# --- US3: invalid input ---

from jobfinder.ashby import InvalidBoardUrl, UnexpectedFormat


@pytest.mark.parametrize(
    "url", ["https://example.com/careers", "https://boards.greenhouse.io/x", "https://jobs.ashbyhq.com/"]
)
def test_parse_board_url_rejects_non_ashby(url):
    with pytest.raises(InvalidBoardUrl):
        parse_board_url(url)


@pytest.mark.parametrize(
    "data",
    [
        {"apiVersion": "2", "jobs": []},
        {"apiVersion": "1", "jobs": [{"title": "No id", "jobUrl": "x"}]},
        {"apiVersion": "1", "jobs": "oops"},
    ],
)
def test_parse_board_rejects_unexpected_format(data):
    with pytest.raises(UnexpectedFormat):
        parse_board(data)
