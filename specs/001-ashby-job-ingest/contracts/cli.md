# Interface Contract: Ashby Job Ingest

The component has two entry points: a CLI for the operator and a Python function for the pipeline (FR-011). Both share the storage contract in [schema.sql](schema.sql).

## CLI

```text
python -m jobfinder.ashby URL [URL ...] [--db PATH] [--delay SECONDS]
```

| Argument | Default | Meaning |
|---|---|---|
| `URL` | (required) | One or more `https://jobs.ashbyhq.com/{slug}[/...]` URLs |
| `--db` | `$JOBFINDER_DB` or `data/jobfinder.db` | SQLite file. Created, with the schema applied, if missing |
| `--delay` | `1.0` | Seconds to wait between boards (FR-012) |

**stdout**: one line per board.

```text
ashby: found=74 added=74 updated=0 unchanged=0 closed=0 reopened=0
ashby: found=74 added=0 updated=1 unchanged=73 closed=0 reopened=0
```

**stderr** on failure (one line per board that failed):

```text
example.com: ERROR not a recognized Ashby job board URL
nosuchco: ERROR board not found (HTTP 404)
acme: ERROR could not reach Ashby: <reason>
acme: ERROR unexpected response format: <pydantic summary>
```

**Exit code**: `0` if every board succeeded, `1` if any board failed. Boards are independent: one failure doesn't stop the others.

## Python

```python
def ingest_board(url: str, conn: sqlite3.Connection, session: requests.Session, now: datetime) -> RunSummary
```

- Raises `AshbyError` (with subclasses `InvalidBoardUrl`, `BoardNotFound`, `FetchFailed`, `UnexpectedFormat`). Before raising, it records `last_error` on the board if that board is already in the database. Unknown boards (including `InvalidBoardUrl` and 404s for new slugs) leave no row behind.
- `RunSummary` is a frozen dataclass: `slug, found, added, updated, unchanged, closed, reopened`.
- `now` is a timezone-aware UTC `datetime`. The database layer stores it as `now.isoformat()` text (see data-model.md).
- All dependencies (database connection, HTTP session, clock) are passed in (constitution principle 4).

## Upstream contract (Ashby, which we don't own)

`GET https://api.ashbyhq.com/posting-api/job-board/{slug}?includeCompensation=true`, which must return `apiVersion == "1"`. Any other version, a missing required field (`jobs[].id`, `title`, `jobUrl`) or a wrong type is reported as `UnexpectedFormat`. Unknown extra fields are ignored. See [research.md §1](../research.md).
