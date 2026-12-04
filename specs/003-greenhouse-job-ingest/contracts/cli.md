# Interface Contract: Greenhouse Job Ingest

This mirrors the Ashby contract ([spec 001 contracts/cli.md](../../001-ashby-job-ingest/contracts/cli.md)) so the operator and the pipeline use both components the same way. Storage follows [data-model.md](../data-model.md) (schema v2).

## CLI

```text
python -m jobfinder.greenhouse URL [URL ...] [--db PATH] [--delay SECONDS]
```

| Argument | Default | Meaning |
|---|---|---|
| `URL` | (required) | One or more Greenhouse board or job URLs (accepted forms: [research.md §2](../research.md)) |
| `--db` | `$JOBFINDER_DB` or `data/jobfinder.db` | SQLite file. Created at v2 if missing. A v1 file is refused with a rebuild message |
| `--delay` | `1.0` | Seconds to wait between boards |

**stdout**: one line per successful board, in the same format as Ashby:

```text
stripe: found=761 added=761 updated=0 unchanged=0 closed=0 reopened=0
```

**stderr**: one line per failed board:

```text
example.com: ERROR not a recognized Greenhouse job board URL
nosuchco: ERROR board not found (HTTP 404)
acme: ERROR could not reach Greenhouse: <reason>
acme: ERROR unexpected response format: <location>: <message>
```

**Exit code**: `0` if all boards succeeded, `1` if any failed. Boards are processed independently.

## Python

```python
def ingest_board(url: str, conn: sqlite3.Connection, session: requests.Session, now: datetime) -> RunSummary
```

- `now` is a timezone-aware UTC `datetime`. The database layer stores it as `now.isoformat()`.
- Raises `GreenhouseError`, with the subclasses `InvalidBoardUrl`, `BoardNotFound`, `FetchFailed` and `UnexpectedFormat`. On failure it records `last_error` only if the board is already in the database (ats `greenhouse`, this slug). Unknown boards leave no row behind.
- `RunSummary` is the shared frozen dataclass from `jobfinder.db`: `slug, found, added, updated, unchanged, closed, reopened`.

## Shared storage functions (`jobfinder.db`, changed in v2)

```python
def apply_board(conn, ats: str, slug: str, url: str, rows: list[dict], now: datetime) -> RunSummary
def record_failure(conn, ats: str, slug: str, error: str, now: datetime) -> None
```

`rows` use the shared job columns from data-model.md, keyed by `ats_job_id`. The Ashby component's public interface (`jobfinder.ashby.ingest_board`, `main` and its exceptions) is unchanged.

## Upstream contract (Greenhouse, which we don't own)

`GET https://boards-api.greenhouse.io/v1/boards/{token}/jobs?content=true` must return an object with a `jobs` list. Each job must have `id` (integer), `title` (string) and `absolute_url` (string). `location`, `departments`, `offices`, `first_published` and `updated_at` are optional. Any missing required field or wrong type is reported as `UnexpectedFormat`. Unknown extra fields are ignored. `content` (the description) is never read.
