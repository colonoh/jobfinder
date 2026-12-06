"""Collect the open jobs on a Lever job board and store them (spec 004-lever-job-ingest)."""

import json
import sqlite3
import sys
from datetime import UTC, datetime
from urllib.parse import urlsplit

import requests
from pydantic import BaseModel, ConfigDict

from jobfinder import ats
from jobfinder.ats import BoardNotFound, FetchFailed, InvalidBoardUrl, UnexpectedFormat  # noqa: F401 (public names)
from jobfinder.db import RunSummary

API_URL = "https://api.lever.co/v0/postings/{slug}"
BOARD_HOST = "jobs.lever.co"
BOARD_URL = "https://jobs.lever.co/{slug}"
WORKPLACE = {"onsite": "OnSite", "remote": "Remote", "hybrid": "Hybrid"}  # shared-column vocabulary

LeverError = ats.AtsError


# --- Upstream contract: Lever Postings API v0. Long-form text fields are deliberately not declared. ---


class _Model(BaseModel):
    model_config = ConfigDict(extra="ignore")


class Categories(_Model):
    team: str | None = None
    department: str | None = None
    location: str | None = None
    commitment: str | None = None
    allLocations: list[str] = []


class SalaryRange(_Model):
    min: float | None = None
    max: float | None = None
    currency: str | None = None
    interval: str | None = None


class Posting(_Model):
    id: str
    text: str
    hostedUrl: str
    applyUrl: str | None = None
    categories: Categories = Categories()
    workplaceType: str | None = None
    createdAt: int | None = None
    salaryRange: SalaryRange | None = None


def parse_board_url(url: str) -> str:
    """Return the board slug from a jobs.lever.co URL. Case is kept: Lever slugs are case-sensitive."""
    parts = urlsplit(url.strip())
    segments = [s for s in parts.path.split("/") if s]
    if parts.scheme not in ("http", "https") or parts.hostname != BOARD_HOST or not segments:
        raise InvalidBoardUrl("not a recognized Lever job board URL")
    return segments[0]


def fetch_board(slug: str, session: requests.Session) -> list:
    return ats.fetch_json(API_URL.format(slug=slug), {"mode": "json"}, session, "Lever")


def parse_board(data: list) -> list[Posting]:
    return ats.validate(list[Posting], data)


def _amount(value: float) -> str:
    return f"{int(value):,}" if value == int(value) else f"{value:,}"


def _compensation(s: SalaryRange | None) -> str | None:
    if s is None or s.currency is None or s.min is None or s.max is None:
        return None
    text = f"{s.currency} {_amount(s.min)} – {_amount(s.max)}"
    return f"{text} ({s.interval})" if s.interval else text


def to_job_row(p: Posting) -> dict:
    """Map a Lever posting to the shared job columns; is_remote and updated_at are left out (NULL)."""
    c = p.categories
    locations = [c.location, *c.allLocations]
    return {
        "ats_job_id": p.id,
        "title": p.text,
        "team": c.team,
        "department": c.department,
        "locations": json.dumps(list(dict.fromkeys(loc for loc in locations if loc))),  # de-duplicated, order kept
        "workplace_type": WORKPLACE.get(p.workplaceType or ""),
        "employment_type": c.commitment,
        "compensation": _compensation(p.salaryRange),
        "job_url": p.hostedUrl,
        "apply_url": p.applyUrl,
        "published_at": datetime.fromtimestamp(p.createdAt / 1000, UTC).isoformat() if p.createdAt else None,
    }


def ingest_board(url: str, conn: sqlite3.Connection, session: requests.Session, now: datetime) -> RunSummary:
    """Collect every listed job on the board at `url` and save it. Raises LeverError on failure."""
    slug = parse_board_url(url)
    return ats.ingest(
        conn, "lever", slug, BOARD_URL.format(slug=slug), now,
        lambda: [to_job_row(p) for p in parse_board(fetch_board(slug, session))],
    )


def main(argv: list[str] | None = None) -> int:
    return ats.run_cli(
        argv,
        prog="python -m jobfinder.lever",
        source="Lever",
        parse_board_url=parse_board_url,
        ingest_board=ingest_board,
        description=__doc__,
    )


if __name__ == "__main__":
    sys.exit(main())
