"""Shared ATS helpers. Only HTTP (not ours) is faked; ingest/run_cli are covered via the real ATS modules."""

import pytest
import requests
import responses
from pydantic import BaseModel

from jobfinder import ats

URL = "https://example.test/board"


@responses.activate
def test_fetch_json_returns_parsed_body_and_sends_identity():
    responses.get(URL, json=[{"x": 1}])
    assert ats.fetch_json(URL, {"mode": "json"}, requests.Session(), "Src") == [{"x": 1}]
    request = responses.calls[0].request
    assert request.headers["User-Agent"] == ats.USER_AGENT
    assert "mode=json" in request.url


@pytest.mark.parametrize(
    "mock, error, message",
    [
        (dict(status=404), ats.BoardNotFound, "board not found (HTTP 404)"),
        (dict(status=500), ats.FetchFailed, "could not reach Src: HTTP 500"),
        (dict(body=requests.ConnectionError("down")), ats.FetchFailed, "could not reach Src: down"),
        (dict(body="not json"), ats.UnexpectedFormat, "unexpected response format: body is not JSON"),
    ],
)
@responses.activate
def test_fetch_json_maps_failures(mock, error, message):
    responses.get(URL, **mock)
    with pytest.raises(error) as excinfo:
        ats.fetch_json(URL, {}, requests.Session(), "Src")
    assert str(excinfo.value) == message
    assert isinstance(excinfo.value, ats.AtsError)


class Item(BaseModel):  # test data shape, not a stand-in for project code
    id: int


def test_validate_returns_typed_value():
    assert ats.validate(list[Item], [{"id": 1}]) == [Item(id=1)]


def test_validate_wraps_errors_with_location():
    with pytest.raises(ats.UnexpectedFormat) as excinfo:
        ats.validate(list[Item], [{"id": "abc"}])
    assert str(excinfo.value).startswith("unexpected response format: 0.id:")
