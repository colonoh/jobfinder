"""SQLite storage for jobfinder (schema contract: schema.sql, version 1)."""

import sqlite3
from datetime import datetime
from importlib.resources import files
from pathlib import Path

SCHEMA_VERSION = 1


def connect(path: str | Path) -> sqlite3.Connection:
    """Open the database at `path`, creating it and applying the schema if needed."""
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(path, isolation_level=None)  # we manage transactions ourselves
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    version = conn.execute("PRAGMA user_version").fetchone()[0]
    if version == 0:
        conn.executescript(files("jobfinder").joinpath("schema.sql").read_text())
    elif version > SCHEMA_VERSION:
        raise RuntimeError(f"database schema v{version} is newer than supported v{SCHEMA_VERSION}")
    return conn


def apply_board(conn: sqlite3.Connection, slug: str, url: str, rows: list[dict], now: datetime) -> dict[str, int]:
    """Save one successful collection of a board in a single transaction.

    New jobs are added, changed ones updated in place (id and first_seen_at kept), jobs that came back
    are reopened, and open jobs missing from `rows` are closed. Returns per-outcome counts.
    """
    ts = now.isoformat()
    counts = dict(found=len(rows), added=0, updated=0, unchanged=0, closed=0, reopened=0)
    conn.execute("BEGIN IMMEDIATE")
    try:
        conn.execute(
            """INSERT INTO boards (slug, ats, url, last_attempt_at, last_success_at, last_error)
               VALUES (?, 'ashby', ?, ?, ?, NULL)
               ON CONFLICT(slug) DO UPDATE SET url = excluded.url, last_attempt_at = excluded.last_attempt_at,
                   last_success_at = excluded.last_success_at, last_error = NULL""",
            (slug, url, ts, ts),
        )
        for row in rows:
            old = conn.execute(
                "SELECT * FROM jobs WHERE board_slug = ? AND ashby_id = ?", (slug, row["ashby_id"])
            ).fetchone()
            if old is None:
                conn.execute(
                    f"""INSERT INTO jobs (board_slug, {", ".join(row)}, first_seen_at, last_seen_at)
                        VALUES (?, {", ".join("?" * len(row))}, ?, ?)""",
                    (slug, *row.values(), ts, ts),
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
        seen = [row["ashby_id"] for row in rows]
        cur = conn.execute(
            f"""UPDATE jobs SET closed_at = ? WHERE board_slug = ? AND closed_at IS NULL
                AND ashby_id NOT IN ({", ".join("?" * len(seen))})""",
            (ts, slug, *seen),
        )
        counts["closed"] = cur.rowcount
        conn.execute("COMMIT")
    except BaseException:
        conn.execute("ROLLBACK")
        raise
    return counts


def record_failure(conn: sqlite3.Connection, slug: str, error: str, now: datetime) -> None:
    """Note a failed run on an already-known board. Never touches jobs (FR-008) and never creates
    a board row, so a mistyped or missing board leaves no trace (spec US3: "saves nothing")."""
    conn.execute(
        "UPDATE boards SET last_attempt_at = ?, last_error = ? WHERE slug = ?",
        (now.isoformat(), error, slug),
    )
