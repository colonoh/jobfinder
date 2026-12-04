"""Collect the open jobs on an Ashby job board and store them (spec 001-ashby-job-ingest)."""

import argparse
import json
import os
import sqlite3
import sys
import time
from datetime import UTC, datetime
from typing import Literal
from urllib.parse import urlsplit

import requests
from pydantic import BaseModel, ConfigDict, ValidationError

from jobfinder import db
from jobfinder.db import RunSummary  # re-exported: part of this module's public interface

API_URL = "https://api.ashbyhq.com/posting-api/job-board/{slug}"
BOARD_HOST = "jobs.ashbyhq.com"
USER_AGENT = "jobfinder/0.1 (personal job search tool)"


class AshbyError(Exception):
    """Base class for every failure this module reports."""


class InvalidBoardUrl(AshbyError):
    pass


class BoardNotFound(AshbyError):
    pass


class FetchFailed(AshbyError):
    pass


class UnexpectedFormat(AshbyError):
    pass


# --- Upstream contract: Ashby Job Postings API v1. Description fields are deliberately not declared. ---


class _Model(BaseModel):
    model_config = ConfigDict(extra="ignore")


class Location(_Model):
    location: str


class Compensation(_Model):
    compensationTierSummary: str | None = None


class Posting(_Model):
    id: str
    title: str
    jobUrl: str
    department: str | None = None
    team: str | None = None
    location: str | None = None
    secondaryLocations: list[Location] = []
    workplaceType: str | None = None
    isRemote: bool | None = None
    isListed: bool | None = None
    employmentType: str | None = None
    publishedAt: str | None = None
    applyUrl: str | None = None
    compensation: Compensation | None = None


class Board(_Model):
    apiVersion: Literal["1"]
    jobs: list[Posting]


def parse_board_url(url: str) -> str:
    """Return the lowercased board slug from a jobs.ashbyhq.com URL."""
    parts = urlsplit(url.strip())
    segments = [s for s in parts.path.split("/") if s]
    if parts.scheme not in ("http", "https") or parts.hostname != BOARD_HOST or not segments:
        raise InvalidBoardUrl("not a recognized Ashby job board URL")
    return segments[0].lower()


def fetch_board(slug: str, session: requests.Session) -> dict:
    try:
        response = session.get(
            API_URL.format(slug=slug),
            params={"includeCompensation": "true"},
            headers={"User-Agent": USER_AGENT},
            timeout=30,
        )
    except requests.RequestException as exc:
        raise FetchFailed(f"could not reach Ashby: {exc}") from exc
    if response.status_code == 404:
        raise BoardNotFound("board not found (HTTP 404)")
    if not response.ok:
        raise FetchFailed(f"could not reach Ashby: HTTP {response.status_code}")
    try:
        return response.json()
    except ValueError as exc:
        raise UnexpectedFormat("unexpected response format: body is not JSON") from exc


def parse_board(data: dict) -> list[Posting]:
    try:
        board = Board.model_validate(data)
    except ValidationError as exc:
        first = exc.errors()[0]
        where = ".".join(str(part) for part in first["loc"])
        raise UnexpectedFormat(f"unexpected response format: {where}: {first['msg']}") from exc
    return [p for p in board.jobs if p.isListed is not False]


def to_job_row(p: Posting) -> dict:
    locations = [p.location] if p.location else []
    locations += [s.location for s in p.secondaryLocations]
    return {
        "ats_job_id": p.id,
        "title": p.title,
        "department": p.department,
        "team": p.team,
        "locations": json.dumps(list(dict.fromkeys(locations))),  # de-duplicated, order kept
        "workplace_type": p.workplaceType,
        "is_remote": None if p.isRemote is None else int(p.isRemote),
        "employment_type": p.employmentType,
        "compensation": p.compensation.compensationTierSummary if p.compensation else None,
        "job_url": p.jobUrl,
        "apply_url": p.applyUrl,
        "published_at": p.publishedAt,
    }


def ingest_board(url: str, conn: sqlite3.Connection, session: requests.Session, now: datetime) -> RunSummary:
    """Collect every listed job on the board at `url` and save it. Raises AshbyError on failure."""
    slug = parse_board_url(url)
    board_url = f"https://{BOARD_HOST}/{slug}"
    try:
        rows = [to_job_row(p) for p in parse_board(fetch_board(slug, session))]
    except AshbyError as exc:
        db.record_failure(conn, "ashby", slug, str(exc), now)
        raise
    return db.apply_board(conn, "ashby", slug, board_url, rows, now)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m jobfinder.ashby", description=__doc__)
    parser.add_argument("urls", nargs="+", metavar="URL", help="Ashby job board URL(s)")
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
        except AshbyError as exc:
            failed = True
            print(f"{name}: ERROR {exc}", file=sys.stderr)
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
