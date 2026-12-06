"""Collect the open jobs on a Greenhouse job board and store them (spec 003-greenhouse-job-ingest)."""

import json
import sqlite3
import sys
from datetime import datetime
from urllib.parse import parse_qs, urlsplit

import requests
from pydantic import BaseModel, ConfigDict

from jobfinder import ats
from jobfinder.ats import BoardNotFound, FetchFailed, InvalidBoardUrl, UnexpectedFormat  # noqa: F401 (public names)
from jobfinder.db import RunSummary  # re-exported: part of this module's public interface

API_URL = "https://boards-api.greenhouse.io/v1/boards/{slug}/jobs"
BOARD_HOSTS = {"boards.greenhouse.io", "job-boards.greenhouse.io"}
BOARD_URL = "https://job-boards.greenhouse.io/{slug}"


GreenhouseError = ats.AtsError  # kept for compatibility; shared by all ATS components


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
    return ats.fetch_json(API_URL.format(slug=slug), {'content': 'true'}, session, "Greenhouse")


def parse_board(data: dict) -> list[Job]:
    return ats.validate(Board, data).jobs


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
    return ats.ingest(
        conn, "greenhouse", slug, BOARD_URL.format(slug=slug), now,
        lambda: [to_job_row(job) for job in parse_board(fetch_board(slug, session))],
    )


def main(argv: list[str] | None = None) -> int:
    return ats.run_cli(
        argv,
        prog="python -m jobfinder.greenhouse",
        source="Greenhouse",
        parse_board_url=parse_board_url,
        ingest_board=ingest_board,
        description=__doc__,
    )


if __name__ == "__main__":
    sys.exit(main())
