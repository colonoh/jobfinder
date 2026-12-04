"""SQLite storage shared by all ATS components (schema contract: schema.sql, version 2)."""

import sqlite3
from dataclasses import dataclass
from datetime import datetime
from importlib.resources import files
from pathlib import Path

SCHEMA_VERSION = 2


@dataclass(frozen=True)
class RunSummary:
    slug: str
    found: int
    added: int
    updated: int
    unchanged: int
    closed: int
    reopened: int

    def __str__(self) -> str:
        return (
            f"{self.slug}: found={self.found} added={self.added} updated={self.updated} "
            f"unchanged={self.unchanged} closed={self.closed} reopened={self.reopened}"
        )


def connect(path: str | Path) -> sqlite3.Connection:
    """Open the database at `path`, creating it at the current schema if new.

    Older schemas are refused, not migrated: no production data existed when v2 was introduced.
    """
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(path, isolation_level=None)  # we manage transactions ourselves
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    version = conn.execute("PRAGMA user_version").fetchone()[0]
    if version == 0:
        conn.executescript(files("jobfinder").joinpath("schema.sql").read_text())
    elif version < SCHEMA_VERSION:
        conn.close()
        raise RuntimeError(f"database is schema v{version}; delete it and re-run collection to rebuild at v{SCHEMA_VERSION}")
    elif version > SCHEMA_VERSION:
        conn.close()
        raise RuntimeError(f"database schema v{version} is newer than supported v{SCHEMA_VERSION}")
    return conn


def apply_board(
    conn: sqlite3.Connection, ats: str, slug: str, url: str, rows: list[dict], now: datetime
) -> RunSummary:
    """Save one successful collection of a board in a single transaction.

    New jobs are added, changed ones updated in place (id and first_seen_at kept), jobs that came back
    are reopened, and open jobs of this board missing from `rows` are closed.
    """
    ts = now.isoformat()
    counts = dict(found=len(rows), added=0, updated=0, unchanged=0, closed=0, reopened=0)
    conn.execute("BEGIN IMMEDIATE")
    try:
        board_id = conn.execute(
            """INSERT INTO boards (ats, slug, url, last_attempt_at, last_success_at, last_error)
               VALUES (?, ?, ?, ?, ?, NULL)
               ON CONFLICT(ats, slug) DO UPDATE SET url = excluded.url, last_attempt_at = excluded.last_attempt_at,
                   last_success_at = excluded.last_success_at, last_error = NULL
               RETURNING id""",
            (ats, slug, url, ts, ts),
        ).fetchone()[0]
        for row in rows:
            old = conn.execute(
                "SELECT * FROM jobs WHERE board_id = ? AND ats_job_id = ?", (board_id, row["ats_job_id"])
            ).fetchone()
            if old is None:
                conn.execute(
                    f"""INSERT INTO jobs (board_id, {", ".join(row)}, first_seen_at, last_seen_at)
                        VALUES (?, {", ".join("?" * len(row))}, ?, ?)""",
                    (board_id, *row.values(), ts, ts),
                )
                counts["added"] += 1
                continue
            if old["closed_at"] is not None:
                counts["reopened"] += 1
            elif any(old[k] != v for k, v in row.items()):
                counts["updated"] += 1
            else:
                counts["unchanged"] += 1
            conn.execute(
                f"""UPDATE jobs SET {", ".join(f"{k} = ?" for k in row)}, last_seen_at = ?, closed_at = NULL
                    WHERE id = ?""",
                (*row.values(), ts, old["id"]),
            )
        seen = [row["ats_job_id"] for row in rows]
        cur = conn.execute(
            f"""UPDATE jobs SET closed_at = ? WHERE board_id = ? AND closed_at IS NULL
                AND ats_job_id NOT IN ({", ".join("?" * len(seen))})""",
            (ts, board_id, *seen),
        )
        counts["closed"] = cur.rowcount
        conn.execute("COMMIT")
    except BaseException:
        conn.execute("ROLLBACK")
        raise
    return RunSummary(slug, **counts)


def record_failure(conn: sqlite3.Connection, ats: str, slug: str, error: str, now: datetime) -> None:
    """Note a failed run on an already-known board. Never touches jobs and never creates
    a board row, so a mistyped or missing board leaves no trace."""
    conn.execute(
        "UPDATE boards SET last_attempt_at = ?, last_error = ? WHERE ats = ? AND slug = ?",
        (now.isoformat(), error, ats, slug),
    )
