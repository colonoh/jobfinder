import json
from pathlib import Path

import pytest

from jobfinder.greenhouse import parse_board, parse_board_url, to_job_row


@pytest.fixture
def gh_json():
    return json.loads((Path(__file__).parents[1] / "fixtures" / "greenhouse_board.json").read_text())


@pytest.mark.parametrize(
    "url",
    [
        "https://job-boards.greenhouse.io/discord",
        "http://boards.greenhouse.io/Discord/",
        "https://job-boards.greenhouse.io/discord/jobs/8945798002?gh_jid=1",
        "https://boards.greenhouse.io/embed/job_board?for=discord",
        "https://boards.greenhouse.io/embed/job_app?for=discord&token=123",
        "https://job-boards.greenhouse.io/embed/job_board?for=DISCORD",
    ],
)
def test_parse_board_url_forms(url):
    assert parse_board_url(url) == "discord"


def test_parse_board_returns_all_jobs(gh_json):
    assert len(parse_board(gh_json)) == 3


def test_offices_folded_into_locations_deduplicated(gh_json):
    row = to_job_row(parse_board(gh_json)[0])
    locations = json.loads(row["locations"])
    assert locations[0] == "Milan, Italy"  # location.name first
    assert locations.count("Milan, Italy") == 1  # office duplicate removed
    assert "Barcelona, Spain" in locations and len(locations) == 6


def test_office_without_location_uses_name(gh_json):
    row = to_job_row(parse_board(gh_json)[2])
    assert json.loads(row["locations"]) == ["Japan"]


def test_absent_fields_are_none(gh_json):
    row = to_job_row(parse_board(gh_json)[1])
    assert row["department"] is None and row["published_at"] is None and row["updated_at"] is None
    assert json.loads(row["locations"]) == ["Barcelona, Spain"]


def test_maps_listing_fields(gh_json):
    source = gh_json["jobs"][0]
    row = to_job_row(parse_board(gh_json)[0])
    assert row["ats_job_id"] == str(source["id"])
    assert row["title"] == source["title"]
    assert row["job_url"] == source["absolute_url"]
    assert row["department"] == "Sales"
    assert row["published_at"] == source["first_published"]
    assert row["updated_at"] == source["updated_at"]
    for column in ("team", "workplace_type", "is_remote", "employment_type", "compensation", "apply_url"):
        assert row.get(column) is None


def test_no_description_text_in_rows(gh_json):
    for job in parse_board(gh_json):
        assert "DESCRIPTION-PLACEHOLDER" not in json.dumps(to_job_row(job))


# --- US3: invalid input ---

from jobfinder.greenhouse import InvalidBoardUrl, UnexpectedFormat


@pytest.mark.parametrize(
    "url",
    [
        "https://jobs.ashbyhq.com/linear",
        "https://job-boards.eu.greenhouse.io/x",
        "https://job-boards.greenhouse.io/",
        "https://boards.greenhouse.io/embed/job_board",
        "https://example.com/careers",
    ],
)
def test_parse_board_url_rejects(url):
    with pytest.raises(InvalidBoardUrl):
        parse_board_url(url)


@pytest.mark.parametrize(
    "data",
    [
        {"jobs": "oops"},
        {"jobs": [{"title": "No id", "absolute_url": "x"}]},
        {"jobs": [{"id": "abc", "title": "t", "absolute_url": "x"}]},
        {},
    ],
)
def test_parse_board_rejects_unexpected_format(data):
    with pytest.raises(UnexpectedFormat):
        parse_board(data)
