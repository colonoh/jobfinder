"""Collect the open jobs on an Ashby job board and store them (spec 001-ashby-job-ingest)."""

import json
import sqlite3
import sys
from datetime import datetime
from typing import Literal
from urllib.parse import urlsplit

import requests
from pydantic import BaseModel, ConfigDict

from jobfinder import ats
from jobfinder.ats import BoardNotFound, FetchFailed, InvalidBoardUrl, UnexpectedFormat  # noqa: F401 (public names)
from jobfinder.db import RunSummary  # re-exported: part of this module's public interface

API_URL = "https://api.ashbyhq.com/posting-api/job-board/{slug}"
BOARD_HOST = "jobs.ashbyhq.com"


AshbyError = ats.AtsError  # kept for compatibility; shared by all ATS components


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
    return ats.fetch_json(API_URL.format(slug=slug), {'includeCompensation': 'true'}, session, "Ashby")


def parse_board(data: dict) -> list[Posting]:
    return [p for p in ats.validate(Board, data).jobs if p.isListed is not False]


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
    return ats.ingest(
        conn, "ashby", slug, f"https://{BOARD_HOST}/{slug}", now,
        lambda: [to_job_row(p) for p in parse_board(fetch_board(slug, session))],
    )


def main(argv: list[str] | None = None) -> int:
    return ats.run_cli(
        argv,
        prog="python -m jobfinder.ashby",
        source="Ashby",
        parse_board_url=parse_board_url,
        ingest_board=ingest_board,
        description=__doc__,
    )


if __name__ == "__main__":
    sys.exit(main())
