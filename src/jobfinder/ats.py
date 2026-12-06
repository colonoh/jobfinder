"""Helpers shared by the ATS components (ashby, greenhouse, lever): errors, fetching, validation,
the ingest/failure flow and the CLI loop. Plain functions; each ATS module stays readable on its own."""

import argparse
import os
import sqlite3
import sys
import time
from collections.abc import Callable
from datetime import UTC, datetime
from typing import Any, TypeVar
from urllib.parse import urlsplit

import requests
from pydantic import TypeAdapter, ValidationError

from jobfinder import db
from jobfinder.db import RunSummary

USER_AGENT = "jobfinder/0.1 (personal job search tool)"

T = TypeVar("T")


class AtsError(Exception):
    """Base class for every failure an ATS component reports."""


class InvalidBoardUrl(AtsError):
    pass


class BoardNotFound(AtsError):
    pass


class FetchFailed(AtsError):
    pass


class UnexpectedFormat(AtsError):
    pass


def fetch_json(url: str, params: dict, session: requests.Session, source: str) -> Any:
    """GET `url` politely and return the parsed JSON body, mapping every failure to an AtsError."""
    try:
        response = session.get(url, params=params, headers={"User-Agent": USER_AGENT}, timeout=30)
    except requests.RequestException as exc:
        raise FetchFailed(f"could not reach {source}: {exc}") from exc
    if response.status_code == 404:
        raise BoardNotFound("board not found (HTTP 404)")
    if not response.ok:
        raise FetchFailed(f"could not reach {source}: HTTP {response.status_code}")
    try:
        return response.json()
    except ValueError as exc:
        raise UnexpectedFormat("unexpected response format: body is not JSON") from exc


def validate(type_: type[T], data: Any) -> T:
    """Validate upstream data against the declared contract, or raise UnexpectedFormat."""
    try:
        return TypeAdapter(type_).validate_python(data)
    except ValidationError as exc:
        first = exc.errors()[0]
        where = ".".join(str(part) for part in first["loc"])
        raise UnexpectedFormat(f"unexpected response format: {where}: {first['msg']}") from exc


def ingest(
    conn: sqlite3.Connection,
    ats: str,
    slug: str,
    board_url: str,
    now: datetime,
    collect: Callable[[], list[dict]],
) -> RunSummary:
    """Collect a board's rows and save them; on failure, note it on the (known) board and re-raise."""
    try:
        rows = collect()
    except AtsError as exc:
        db.record_failure(conn, ats, slug, str(exc), now)
        raise
    return db.apply_board(conn, ats, slug, board_url, rows, now)


def run_cli(
    argv: list[str] | None,
    *,
    prog: str,
    source: str,
    parse_board_url: Callable[[str], str],
    ingest_board: Callable[[str, sqlite3.Connection, requests.Session, datetime], RunSummary],
    description: str | None = None,
) -> int:
    """The shared `python -m jobfinder.<ats> URL...` command. Returns the process exit code."""
    parser = argparse.ArgumentParser(prog=prog, description=description)
    parser.add_argument("urls", nargs="+", metavar="URL", help=f"{source} job board URL(s)")
    parser.add_argument("--db", default=os.environ.get("JOBFINDER_DB", "data/jobfinder.db"))
    parser.add_argument("--delay", type=float, default=1.0, help="seconds between boards")
    args = parser.parse_args(argv)

    try:
        conn = db.connect(args.db)
    except RuntimeError as exc:  # unsupported schema version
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
        except AtsError as exc:
            failed = True
            print(f"{name}: ERROR {exc}", file=sys.stderr)
    return 1 if failed else 0
