# Interface Contract: Lever Job Ingest and the shared `jobfinder.ats` helpers

## CLI (same shape as Ashby and Greenhouse)

```text
python -m jobfinder.lever URL [URL ...] [--db PATH] [--delay SECONDS]
docker run … jobfinder jobfinder.lever URL …
```

The arguments, defaults, stdout summary line and exit codes are identical to [spec 003 contracts/cli.md](../../003-greenhouse-job-ingest/contracts/cli.md). The Lever error lines on stderr are:

```text
example.com: ERROR not a recognized Lever job board URL
nosuchco: ERROR board not found (HTTP 404)
acme: ERROR could not reach Lever: <reason>
acme: ERROR unexpected response format: <location>: <message>
data/jobfinder.db: ERROR database is schema v1; delete it and re-run collection to rebuild at v2
```

## Python: `jobfinder.lever`

```python
def ingest_board(url: str, conn: sqlite3.Connection, session: requests.Session, now: datetime) -> RunSummary
def main(argv: list[str] | None = None) -> int
LeverError = jobfinder.ats.AtsError          # plus InvalidBoardUrl, BoardNotFound, FetchFailed, UnexpectedFormat
```

## Python: `jobfinder.ats` (new; shared by every ATS module)

```python
class AtsError(Exception)                     # subclasses: InvalidBoardUrl, BoardNotFound, FetchFailed, UnexpectedFormat
USER_AGENT = "jobfinder/0.1 (personal job search tool)"

def fetch_json(url: str, params: dict, session: requests.Session, source: str) -> Any
    # GET with USER_AGENT and timeout=30. 404 → BoardNotFound("board not found (HTTP 404)");
    # other non-2xx or RequestException → FetchFailed(f"could not reach {source}: …");
    # non-JSON → UnexpectedFormat("unexpected response format: body is not JSON")

def validate(type_: type[T], data: Any) -> T
    # pydantic TypeAdapter(type_).validate_python(data); ValidationError →
    # UnexpectedFormat(f"unexpected response format: {loc}: {msg}") from the first error

def ingest(conn, ats: str, slug: str, board_url: str, now: datetime,
           collect: Callable[[], list[dict]]) -> RunSummary
    # rows = collect(); on AtsError → db.record_failure(conn, ats, slug, str(exc), now) and re-raise;
    # else db.apply_board(conn, ats, slug, board_url, rows, now)

def run_cli(argv: list[str] | None, *, prog: str, source: str,
            parse_board_url: Callable[[str], str],
            ingest_board: Callable[[str, sqlite3.Connection, requests.Session, datetime], RunSummary]) -> int
    # argparse URL+ / --db (JOBFINDER_DB, data/jobfinder.db) / --delay 1.0; refuses an unsupported schema
    # with "<db>: ERROR …"; sleeps between boards; prints the summary or "<host-or-slug>: ERROR <msg>"; returns 0 or 1
```

## Backwards compatibility (FR-015, SC-006)

The following stay importable and behave identically:
- `jobfinder.ashby`: `ingest_board`, `main`, `RunSummary`, `AshbyError`, `InvalidBoardUrl`, `BoardNotFound`, `FetchFailed`, `UnexpectedFormat`, `parse_board_url`, `parse_board`, `fetch_board` and `to_job_row`
- `jobfinder.greenhouse`: the same names, with `GreenhouseError` in place of `AshbyError`

The exception names are aliases of the shared `jobfinder.ats` classes. One consequence: `except AshbyError` now also catches errors raised by other ATS modules. No current caller mixes modules inside one `try` block.

## Upstream contract (Lever, which we don't own)

`GET https://api.lever.co/v0/postings/{slug}?mode=json` must return a JSON list. Each posting must have `id` (str), `text` (str) and `hostedUrl` (str). `categories`, `workplaceType`, `applyUrl`, `createdAt` (int, ms) and `salaryRange` are optional. Unknown fields are ignored, and long-form text fields are never read (data-model.md).
