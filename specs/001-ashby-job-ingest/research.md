# Research: Ashby Job Ingest

All Technical Context unknowns are resolved below. Findings about the Ashby API come from live requests made on 2026-12-04.

## 1. How to read an Ashby job board

- **Decision**: Use Ashby's public Job Postings API: `GET https://api.ashbyhq.com/posting-api/job-board/{slug}?includeCompensation=true`.
- **Rationale**: Ashby publishes and documents this API so companies can build their own careers pages, which makes it explicitly public data (README: "stay legal"). One request returns every listed job as structured JSON, so there's no HTML scraping and no pagination. Observed behaviour:
  - Response: `{"apiVersion": "1", "jobs": [...]}`. A board with 74 jobs returned in one response.
  - An unknown slug returns HTTP **404**. This is how "board not found" is detected.
  - Slugs are **case-insensitive** (`ashby`, `Ashby` and `ASHBY` all return 200), so they're stored lowercased.
  - Each job includes `id` (UUID), `title`, `department`, `team`, `employmentType`, `location`, `secondaryLocations[].location`, `workplaceType`, `isRemote`, `isListed`, `publishedAt`, `jobUrl`, `applyUrl`, `compensation.compensationTierSummary`, plus `descriptionHtml` and `descriptionPlain`.
- **Alternatives considered**: Scraping the `jobs.ashbyhq.com` HTML. Rejected: it's fragile, the pages are rendered by JavaScript, and that site's robots.txt disallows `/api/`. The public posting API on `api.ashbyhq.com` is the supported route.

## 2. Keeping descriptions out (clarification 2026-12-03)

- **Decision**: The model that validates the response declares no description fields, so `descriptionHtml` and `descriptionPlain` are dropped as soon as the response is parsed and never reach storage. A test asserts that no description text ends up in the database.
- **Rationale**: Enforcing this at the boundary is simple and easy to review (constitution principle 5).
- **Alternatives considered**: Removing the fields just before saving. Rejected: it's easier to leak them by accident.

## 3. Language, libraries, packaging

- **Decision**: Python ≥ 3.12, using `requests` (HTTP), `pydantic` v2 (validating the response) and the standard-library `sqlite3` and `argparse`. Dependencies are managed with `uv` and `pyproject.toml`, and the tool runs in a `python:3.13-slim` Docker image.
- **Rationale**: The README asks for Python, existing libraries and Docker on Linux. Pydantic turns "the board returned an unexpected shape" (spec edge case) into a single clear error with no hand-written checks. `uv` is already installed on the dev machine.
- **Alternatives considered**: `httpx`, which has no advantage here because requests are synchronous and one per board. Plain dataclasses with manual validation, which means more code. An ORM such as SQLAlchemy, which is unnecessary for two tables (principle 2).

## 4. Storage

- **Decision**: A single SQLite file (default `data/jobfinder.db`, overridable with `--db` or `JOBFINDER_DB`). The schema lives in `schema.sql`, and its version is tracked with `PRAGMA user_version = 1`.
- **Rationale**: Free, needs no server, and the future frontend and other ATS components can read it directly. A versioned schema meets the constitution's "contract at the boundary" principle and FR-013. Locations are stored as a JSON array in a column, which SQLite's `json_each` can query, so no join table is needed.
- **Alternatives considered**: PostgreSQL, which adds an always-on service and cost for no benefit at this scale. JSON files, which give no safe concurrent updates and no querying.

## 5. Atomic runs, concurrency and closing jobs

- **Decision**: Fetch and validate everything first, then apply all changes for the board in one `BEGIN IMMEDIATE` transaction. Inside it, upsert jobs on `UNIQUE(board_slug, ashby_id)`, set `closed_at` on open jobs that weren't seen, and clear `closed_at` on jobs that reappeared. Nothing is written to `jobs` if fetching or validation fails.
- **Rationale**: Meets FR-008 (never close after a failed run) and FR-009 (all or nothing). `BEGIN IMMEDIATE` plus the unique key stop two runs at once from creating duplicates.
- **Alternatives considered**: Diffing in Python and then issuing separate writes. Rejected: it isn't atomic.

## 6. Polite access (FR-012)

- **Decision**: Each board is one HTTP request, with a descriptive `User-Agent` (`jobfinder/0.1 (personal job search tool)`, with no personal contact details) and a 30-second timeout. When the CLI is given several URLs, it waits at least 1 second between boards (`--delay`, default 1.0).
- **Rationale**: One request per board is already the minimum, and a fixed delay is the simplest rate limit.

## 7. Testing

- **Decision**: `pytest`. Unit tests cover the pure functions: parsing URLs into slugs and mapping API jobs to rows. They use a trimmed fixture of a real response with description text replaced by placeholders. Integration tests use a temporary SQLite file for the database boundary and the `responses` library to fake Ashby's HTTP replies (we mock what we don't own, per principle 6). One opt-in live test (`-m live`) checks a real board.
- **Alternatives considered**: Recording HTTP traffic with VCR. More moving parts than a single JSON fixture.

## 8. Which URLs are accepted

- **Decision**: Accept `http(s)://jobs.ashbyhq.com/{slug}[/...]` with any query string, a trailing slash, or a job ID path. The first path segment is the slug, lowercased. Any other host is rejected with "not a recognized Ashby job board URL".
- **Alternatives considered**: Also detecting Ashby boards embedded on company domains (`?ashby_jid=`). Out of scope, since finding the board address is an earlier pipeline step per the spec's Assumptions.
