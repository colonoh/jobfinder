"""Collect the open jobs on a Greenhouse job board and store them (spec 003-greenhouse-job-ingest)."""

import argparse
import json
import os
import sqlite3
import sys
import time
from datetime import UTC, datetime
from urllib.parse import parse_qs, urlsplit

import requests
from pydantic import BaseModel, ConfigDict, ValidationError

from jobfinder import db
from jobfinder.db import RunSummary

API_URL = "https://boards-api.greenhouse.io/v1/boards/{slug}/jobs"
BOARD_HOSTS = {"boards.greenhouse.io", "job-boards.greenhouse.io"}
BOARD_URL = "https://job-boards.greenhouse.io/{slug}"
USER_AGENT = "jobfinder/0.1 (personal job search tool)"


class GreenhouseError(Exception):
    """Base class for every failure this module reports."""


class InvalidBoardUrl(GreenhouseError):
    pass


class BoardNotFound(GreenhouseError):
    pass


class FetchFailed(GreenhouseError):
    pass


class UnexpectedFormat(GreenhouseError):
    pass


# --- Upstream contract: Greenhouse Job Board API v1. `content` (the description) is deliberately not declared. ---


class _Model(BaseModel):
    model_config = ConfigDict(extra="ignore")


class Named(_Model):
    name: str


class Office(_Model):
    name: str
    location: str | None = None


class Job(_Model):
    id: int
    title: str
    absolute_url: str
    location: Named | None = None
    departments: list[Named] = []
    offices: list[Office] = []
    first_published: str | None = None
    updated_at: str | None = None


class Board(_Model):
    jobs: list[Job]


def parse_board_url(url: str) -> str:
    """Return the lowercased board token from any accepted Greenhouse board or job URL."""
    parts = urlsplit(url.strip())
    segments = [s for s in parts.path.split("/") if s]
    token = None
    if parts.scheme in ("http", "https") and parts.hostname in BOARD_HOSTS and segments:
        if segments[0] == "embed":
            token = parse_qs(parts.query).get("for", [None])[0]
        else:
            token = segments[0]
    if not token:
        raise InvalidBoardUrl("not a recognized Greenhouse job board URL")
    return token.lower()


def fetch_board(slug: str, session: requests.Session) -> dict:
    try:
        response = session.get(
            API_URL.format(slug=slug),
            params={"content": "true"},
            headers={"User-Agent": USER_AGENT},
            timeout=30,
        )
    except requests.RequestException as exc:
        raise FetchFailed(f"could not reach Greenhouse: {exc}") from exc
    if response.status_code == 404:
        raise BoardNotFound("board not found (HTTP 404)")
    if not response.ok:
        raise FetchFailed(f"could not reach Greenhouse: HTTP {response.status_code}")
    try:
        return response.json()
    except ValueError as exc:
        raise UnexpectedFormat("unexpected response format: body is not JSON") from exc


def parse_board(data: dict) -> list[Job]:
    try:
        return Board.model_validate(data).jobs
    except ValidationError as exc:
        first = exc.errors()[0]
        where = ".".join(str(part) for part in first["loc"])
        raise UnexpectedFormat(f"unexpected response format: {where}: {first['msg']}") from exc


def to_job_row(job: Job) -> dict:
    """Map a Greenhouse job to the shared job columns; columns Greenhouse lacks are left out (NULL)."""
    locations = [job.location.name if job.location else None]
    locations += [office.location or office.name for office in job.offices]  # offices folded into locations
    return {
        "ats_job_id": str(job.id),
        "title": job.title,
        "department": ", ".join(d.name for d in job.departments) or None,
        "locations": json.dumps(list(dict.fromkeys(loc for loc in locations if loc))),  # de-duplicated, order kept
        "job_url": job.absolute_url,
        "published_at": job.first_published,
        "updated_at": job.updated_at,
    }


def ingest_board(url: str, conn: sqlite3.Connection, session: requests.Session, now: datetime) -> RunSummary:
    """Collect every listed job on the board at `url` and save it. Raises GreenhouseError on failure."""
    slug = parse_board_url(url)
    try:
        rows = [to_job_row(job) for job in parse_board(fetch_board(slug, session))]
    except GreenhouseError as exc:
        db.record_failure(conn, "greenhouse", slug, str(exc), now)
        raise
    return db.apply_board(conn, "greenhouse", slug, BOARD_URL.format(slug=slug), rows, now)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m jobfinder.greenhouse", description=__doc__)
    parser.add_argument("urls", nargs="+", metavar="URL", help="Greenhouse job board URL(s)")
    parser.add_argument("--db", default=os.environ.get("JOBFINDER_DB", "data/jobfinder.db"))
    parser.add_argument("--delay", type=float, default=1.0, help="seconds between boards")
    args = parser.parse_args(argv)

    try:
        conn = db.connect(args.db)
    except RuntimeError as exc:  # unsupported schema version (FR-015)
        print(f"{args.db}: ERROR {exc}", file=sys.stderr)
        return 1
    session = requests.Session()
    failed = False
    for i, url in enumerate(args.urls):
        if i:
            time.sleep(args.delay)
        try:
            name = urlsplit(url).hostname or url  # until we know it's a valid board
            name = parse_board_url(url)
            print(ingest_board(url, conn, session, datetime.now(UTC)))
        except GreenhouseError as exc:
            failed = True
            print(f"{name}: ERROR {exc}", file=sys.stderr)
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
