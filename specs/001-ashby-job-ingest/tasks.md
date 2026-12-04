---
description: "Task list for Ashby Job Ingest"
---

# Tasks: Ashby Job Ingest

**Input**: Design documents from `specs/001-ashby-job-ingest/`

**Prerequisites**: [plan.md](plan.md), [spec.md](spec.md), [research.md](research.md), [data-model.md](data-model.md), [contracts/](contracts/), [quickstart.md](quickstart.md)

**Tests**: Included. Constitution principle 6 requires unit tests for transformations and integration tests at boundaries, and the spec gives each story an Independent Test. Within each story, write the tests first and confirm they fail before implementing.

**Organization**: Tasks are grouped by user story. Paths follow the single-project layout in plan.md (`src/jobfinder/`, `tests/`).

## Format: `[ID] [P?] [Story] Description`

- **[P]**: Can run in parallel (different files, no dependency on incomplete tasks)
- **[Story]**: US1 / US2 / US3 from spec.md

---

## Phase 1: Setup (Shared Infrastructure)

**Purpose**: Project skeleton, dependencies, test fixture

- [X] T001 Create `pyproject.toml` at the repo root. Use the src layout (package `jobfinder` in `src/`) and `requires-python = ">=3.12"`. Runtime dependencies: `requests` and `pydantic>=2`. Dev dependency group: `pytest` and `responses`. Pytest config: `testpaths = ["tests"]`, a `live` marker registered and excluded by default (`addopts = "-m 'not live'"`). Then run `uv sync`
- [X] T002 [P] Create the empty package `src/jobfinder/__init__.py` and the test directories `tests/unit/`, `tests/integration/` and `tests/fixtures/`
- [X] T003 [P] Add `data/` to `.gitignore` (the default database location per research.md §4)
- [X] T004 [P] Create `tests/fixtures/ashby_board.json`: a trimmed copy of a real response from `https://api.ashbyhq.com/posting-api/job-board/ashby?includeCompensation=true` with `"apiVersion": "1"` and 4 jobs. It must contain (a) one job with several `secondaryLocations`, one of which repeats the primary `location`; (b) one job with `department`, `team`, `compensation`, `applyUrl` and `publishedAt` absent or null; (c) one job with `isListed: false`; (d) one normal job. Replace every `descriptionHtml` and `descriptionPlain` value with the placeholder `"DESCRIPTION-PLACEHOLDER"`. Copyrighted text must never be committed

---

## Phase 2: Foundational (Blocking Prerequisites)

**Purpose**: Storage contract and shared error types that every story uses

**⚠️ CRITICAL**: Finish this phase before starting any user story

- [X] T005 Copy `specs/001-ashby-job-ingest/contracts/schema.sql` verbatim to `src/jobfinder/schema.sql` (schema version 1; columns as defined for `boards.*` and `jobs.*` in data-model.md). Make sure it ships as package data via the build config in `pyproject.toml`
- [X] T006 Implement `connect(path: str | Path) -> sqlite3.Connection` in `src/jobfinder/db.py`. It creates parent directories, opens the connection with `isolation_level=None` (manual transactions) and `row_factory=sqlite3.Row`, and runs `PRAGMA foreign_keys=ON`. It applies `schema.sql` (read with `importlib.resources`) when `PRAGMA user_version` is 0, and raises `RuntimeError` if the version is greater than 1. No module-level side effects (principle 4)
- [X] T007 [P] Define the exception hierarchy in `src/jobfinder/ashby.py` per contracts/cli.md: `AshbyError(Exception)` with subclasses `InvalidBoardUrl`, `BoardNotFound`, `FetchFailed` and `UnexpectedFormat`. Also define the frozen dataclass `RunSummary(slug, found, added, updated, unchanged, closed, reopened)`, plus a `__str__` that renders the stdout line format in contracts/cli.md
- [X] T008 [P] Integration test in `tests/integration/test_db.py`: `connect()` on a fresh `tmp_path` file creates the `boards` and `jobs` tables, gives `user_version == 1`, is safe to call twice on the same file, and leaves `.schema jobs` with no column containing "description" (FR-004)

**Checkpoint**: Schema is created and tested. User stories can begin

---

## Phase 3: User Story 1 - Collect all open jobs from one Ashby board (Priority: P1) 🎯 MVP

**Goal**: The operator passes one board URL, and every listed job is saved with its listing details and linked to the board.

**Independent Test**: Run the CLI against the fixture (faked HTTP) and a live board. The saved open-job count equals the listed count, the fields match the source, and an empty board saves 0 jobs and exits 0.

### Tests for User Story 1 ⚠️ (write first, must fail)

- [X] T009 [P] [US1] Unit tests in `tests/unit/test_ashby.py` for `parse_board_url`. Each of `https://jobs.ashbyhq.com/Ashby`, `http://jobs.ashbyhq.com/ashby/`, `https://jobs.ashbyhq.com/ashby?utm=x` and `https://jobs.ashbyhq.com/ashby/7458d4e9-da2e-47bd-98cb-adfda43d42b2` must return slug `ashby` (research.md §8, spec Edge Cases)
- [X] T010 [P] [US1] Unit tests in `tests/unit/test_ashby.py` for `parse_board(json_dict)` and `to_job_row(posting)`, using the fixture. Check that unlisted jobs are skipped (3 of 4 returned); that `data-model.md` `jobs.locations` is de-duplicated with the primary location first; that absent fields map to `None` (`jobs.department`, `jobs.team`, `jobs.compensation`, `jobs.apply_url`, `jobs.published_at`); that `jobs.compensation` comes from `compensationTierSummary`; and that no value in any row contains `DESCRIPTION-PLACEHOLDER`
- [X] T011 [P] [US1] Integration test in `tests/integration/test_ingest.py`. Use `responses` to serve the fixture for `GET https://api.ashbyhq.com/posting-api/job-board/ashby?includeCompensation=true` and call `ingest_board("https://jobs.ashbyhq.com/ashby", conn, requests.Session(), now)`. Check: `RunSummary(found=3, added=3, ...)`; 3 open `jobs` rows linked to `boards.slug='ashby'`; `boards.url == "https://jobs.ashbyhq.com/ashby"`; `boards.ats == "ashby"`; `jobs.first_seen_at == jobs.last_seen_at == now.isoformat()`; `jobs.closed_at IS NULL`; the outgoing request's `User-Agent` starts with `jobfinder/`. A second case serves `{"apiVersion":"1","jobs":[]}` and expects `found=0` with 0 rows
- [X] T012 [P] [US1] Integration test in `tests/integration/test_ingest.py` for the CLI: `main(["https://jobs.ashbyhq.com/ashby", "--db", str(tmp_path/"jf.db")])` with faked HTTP returns exit code 0 and prints `ashby: found=3 added=3 updated=0 unchanged=0 closed=0 reopened=0` to stdout (contracts/cli.md)

### Implementation for User Story 1

- [X] T013 [US1] Implement `parse_board_url(url: str) -> str` in `src/jobfinder/ashby.py`: accept `http(s)://jobs.ashbyhq.com/{slug}[/...]` and return the lowercased first path segment (`data-model.md` `boards.slug`). Raise `InvalidBoardUrl("not a recognized Ashby job board URL")` for any other host or an empty path
- [X] T014 [US1] Define pydantic v2 models in `src/jobfinder/ashby.py` (`extra="ignore"`): `Board(apiVersion: Literal["1"], jobs: list[Posting])` and `Posting` with fields `id, title, jobUrl` (required) and `department, team, location, secondaryLocations, workplaceType, isRemote, isListed, employmentType, publishedAt, applyUrl, compensation` (optional). **Do not declare `descriptionHtml` or `descriptionPlain`** (research.md §2). Implement `parse_board(data: dict) -> list[Posting]`, which validates and drops postings where `isListed is False`
- [X] T015 [US1] Implement `to_job_row(p: Posting) -> dict` in `src/jobfinder/ashby.py`. It maps to the columns `data-model.md` `jobs.ashby_id`, `jobs.title`, `jobs.department`, `jobs.team`, `jobs.locations` (a JSON string of de-duplicated `[location] + secondaryLocations[].location`), `jobs.workplace_type`, `jobs.is_remote` (bool to 0/1/None), `jobs.employment_type`, `jobs.compensation`, `jobs.job_url`, `jobs.apply_url` and `jobs.published_at`. It's a pure function
- [X] T016 [US1] Implement `fetch_board(slug: str, session: requests.Session) -> dict` in `src/jobfinder/ashby.py`: `GET https://api.ashbyhq.com/posting-api/job-board/{slug}` with `params={"includeCompensation": "true"}`, `headers={"User-Agent": "jobfinder/0.1 (personal job search tool)"}` and `timeout=30`. Call `raise_for_status()` and return `.json()`. US3 adds error mapping
- [X] T017 [US1] Implement `apply_board(conn, slug, url, rows, now: datetime) -> dict[str,int]` in `src/jobfinder/db.py`. It stores every timestamp as `now.isoformat()` (ISO-8601 UTC text, per data-model.md). It runs one `BEGIN IMMEDIATE … COMMIT` transaction, rolling back on exception. It upserts the `boards` row (`data-model.md` `boards.ats='ashby'`, `boards.url`, `boards.last_attempt_at=now`, `boards.last_success_at=now`, `boards.last_error=NULL`) and inserts new jobs with `data-model.md` `jobs.board_slug=slug` (FK to `boards.slug`), `jobs.first_seen_at=now` and `jobs.last_seen_at=now` using `ON CONFLICT(board_slug, ashby_id) DO NOTHING`. It returns `{"found", "added"}` counts. US2 adds update, close and reopen
- [X] T018 [US1] Implement `ingest_board(url, conn, session, now) -> RunSummary` in `src/jobfinder/ashby.py`: `parse_board_url` → `fetch_board` → `parse_board` → `to_job_row` for each posting → `db.apply_board`. The board URL is normalised to `https://jobs.ashbyhq.com/{slug}`
- [X] T019 [US1] Implement `main(argv: list[str] | None = None) -> int` plus an `if __name__ == "__main__"` guard in `src/jobfinder/ashby.py`. It uses argparse with `URL+`, `--db` (default `os.environ.get("JOBFINDER_DB", "data/jobfinder.db")`) and `--delay` (float, default 1.0). It calls `ingest_board` for each URL with `now=datetime.now(UTC)` (a timezone-aware `datetime`, per contracts/cli.md), sleeps `--delay` between boards (not after the last one; FR-012), prints `str(summary)` to stdout and returns 0

**Checkpoint**: `uv run python -m jobfinder.ashby https://jobs.ashbyhq.com/ashby` saves all open jobs. This is the MVP

---

## Phase 4: User Story 2 - Re-run without duplicates and keep the data current (Priority: P2)

**Goal**: Re-runs update jobs in place, close jobs that disappeared and reopen jobs that returned, all atomically and safely even when two runs overlap.

**Independent Test**: Ingest the fixture twice (0 added the second time), then ingest a modified fixture with one job removed, one added and one retitled. The counts and the stored rows match.

### Tests for User Story 2 ⚠️ (write first, must fail)

- [X] T020 [P] [US2] Integration tests in `tests/integration/test_db.py` calling `apply_board` directly with hand-built rows:
  - (a) The same rows twice give `added=0, unchanged=N` and the same row count.
  - (b) A changed `title` gives `updated=1` while keeping `jobs.id` and `jobs.first_seen_at` and advancing `jobs.last_seen_at`.
  - (c) A row omitted on the second run gives `closed=1` with `jobs.closed_at=now2`, and the row is kept.
  - (d) That row present again on a third run gives `reopened=1` with `jobs.closed_at` NULL.
  - (e) Jobs on another board are never closed.
  - (f) An exception raised mid-transaction (e.g. a row missing `title`) leaves the tables unchanged (FR-009).
- [X] T021 [P] [US2] Concurrency test in `tests/integration/test_db.py`: two threads, each with its own `connect()` to the same file, call `apply_board` with the same rows. The end state has no duplicate `(board_slug, ashby_id)` and N rows in total (spec Edge Cases)

### Implementation for User Story 2

- [X] T022 [US2] Extend `apply_board` in `src/jobfinder/db.py`. Replace `DO NOTHING` with `ON CONFLICT(board_slug, ashby_id) DO UPDATE` that sets the listing columns and `jobs.last_seen_at=now`, never changing `data-model.md` `jobs.id` (internal id must stay stable across runs) or `jobs.first_seen_at`, and sets `jobs.closed_at=NULL`. Classify each row as added, updated, unchanged or reopened by reading the existing row first. Then, in the same transaction, `UPDATE jobs SET closed_at=:now WHERE board_slug=:slug AND closed_at IS NULL AND ashby_id NOT IN (seen ids)`, counting `closed` (`data-model.md` `jobs.closed_at` lifecycle). Return all six counts
- [X] T023 [US2] Update `ingest_board` in `src/jobfinder/ashby.py` to fill every `RunSummary` field from the counts `apply_board` now returns

**Checkpoint**: Re-runs are idempotent and keep open/closed status accurate

---

## Phase 5: User Story 3 - Clear feedback when the board can't be read (Priority: P3)

**Goal**: Bad URLs, missing boards, network failures and unexpected responses each give a distinct, clear error and never change saved jobs.

**Independent Test**: Run the CLI with a non-Ashby URL, a board that returns 404, a timeout and malformed JSON. Each gives a specific stderr line, exit code 1, and an unchanged `jobs` table.

### Tests for User Story 3 ⚠️ (write first, must fail)

- [X] T024 [P] [US3] Unit tests in `tests/unit/test_ashby.py`: `parse_board_url` raises `InvalidBoardUrl` for `https://example.com/careers`, `https://boards.greenhouse.io/x` and `https://jobs.ashbyhq.com/`. `parse_board` raises `UnexpectedFormat` for `apiVersion "2"`, a job missing `id`, and `jobs` not being a list
- [X] T025 [P] [US3] Integration tests in `tests/integration/test_ingest.py`. First, ingest the fixture successfully. Then, using `responses`, simulate (a) a 404, (b) a `requests.ConnectionError`, (c) a 500 and (d) a 200 with body `{"jobs": "oops"}`. For each, `ingest_board` raises `BoardNotFound`, `FetchFailed`, `FetchFailed` or `UnexpectedFormat` respectively. The `jobs` rows are byte-for-byte unchanged (no job closed; FR-008). `boards.last_error` is set, and `boards.last_success_at` is unchanged (`data-model.md` `boards.last_error`, `boards.last_success_at`)
- [X] T026 [P] [US3] CLI test in `tests/integration/test_ingest.py`: `main(["https://example.com/x", "https://jobs.ashbyhq.com/ashby", "--db", …, "--delay", "0"])` with a faked 200 for `ashby` prints `example.com: ERROR not a recognized Ashby job board URL` to stderr, still processes `ashby` (stdout summary line) and returns 1

### Implementation for User Story 3

- [X] T027 [US3] Map errors in `fetch_board` in `src/jobfinder/ashby.py`: HTTP 404 → `BoardNotFound("board not found (HTTP 404)")`; other HTTP errors, timeouts and connection errors → `FetchFailed(f"could not reach Ashby: {exc}")`; invalid JSON → `UnexpectedFormat`. In `parse_board`, wrap `pydantic.ValidationError` as `UnexpectedFormat(f"unexpected response format: {short summary}")`
- [X] T028 [US3] Add `record_failure(conn, slug, error, now)` to `src/jobfinder/db.py`. It updates only an existing `boards` row (no insert, so unknown boards leave no trace), setting `data-model.md` `boards.last_attempt_at=now` and `boards.last_error=error` and leaving `boards.last_success_at` alone. It never touches `jobs`. In `ingest_board`, call it from an `except AshbyError` block (except for `InvalidBoardUrl`, which has no slug) and then re-raise
- [X] T029 [US3] Update `main` in `src/jobfinder/ashby.py` to catch `AshbyError` for each URL, print `{slug or host}: ERROR {message}` to stderr, continue with the remaining URLs, and return 1 if any board failed (contracts/cli.md exit codes)

**Checkpoint**: All three stories work and fail safely

---

## Phase 6: Polish & Cross-Cutting Concerns

- [X] T030 [P] Add an opt-in live test `tests/integration/test_live.py` (`@pytest.mark.live`), parametrized over 5 known public Ashby boards: `ashby`, `openai`, `notion`, `ramp` and `linear` (all confirmed live on 2026-12-04, with 31–884 jobs each). For each board, ingest `https://jobs.ashbyhq.com/{slug}` into `tmp_path` and check that `found > 0`, `found == added`, and the open-job row count equals the number of listed jobs in a separate raw API fetch (SC-001). Use `--delay`-style spacing (≥ 1 s between boards, FR-012). `openai` (~880 jobs) also serves as a real-world check on SC-004 timing
- [X] T031 [P] Create a `Dockerfile` at the repo root: `python:3.13-slim`, install with `uv` from `pyproject.toml` (no dev dependencies), `WORKDIR /app`, `VOLUME /app/data`, `ENTRYPOINT ["python", "-m", "jobfinder.ashby"]`
- [X] T032 [P] Add a "Running the Ashby ingester" section to `README.md` with the `uv run` and `docker run -v $PWD/data:/app/data jobfinder <url>` commands, linking to `specs/001-ashby-job-ingest/quickstart.md`
- [X] T033 Run every step in `specs/001-ashby-job-ingest/quickstart.md` (1–7) and fix any mismatch. Confirm that `src/jobfinder/` stays small enough to review in one sitting (SC-006; aim for under ~250 lines)

---

## Dependencies & Execution Order

- **Setup (T001–T004)** → **Foundational (T005–T008)** → **US1 (T009–T019)** → **US2 (T020–T023)** and **US3 (T024–T029)** → **Polish (T030–T033)**
- US2 and US3 each depend only on US1 (they extend `apply_board`, `fetch_board`, `ingest_board` and `main`) and are independent of each other. Both edit `src/jobfinder/ashby.py` and `db.py`, so do them one after the other unless you merge carefully.
- Within each story: tests first (they must fail), then implementation in the listed order. Most US1 implementation tasks touch `ashby.py`, so they run in sequence.

## Parallel Opportunities

- **Setup**: T002, T003 and T004 together after T001
- **Foundational**: T007 and T008 together, alongside T005 → T006
- **US1 tests**: T009, T010, T011 and T012 together (T009 and T010 share a file, so append carefully or write them in one go)
- **US2 tests**: T020 and T021 together
- **US3 tests**: T024, T025 and T026 together
- **Polish**: T030, T031 and T032 together

```text
# Example: launch the US1 tests together
T009  tests/unit/test_ashby.py          (URL parsing)
T011  tests/integration/test_ingest.py  (ingest_board happy path + empty board)
T012  tests/integration/test_ingest.py  (CLI output)
```

## Implementation Strategy

1. **MVP**: Phase 1, then Phase 2, then Phase 3 (US1). Stop and validate with quickstart steps 1–2. This already fills the database from a single board.
2. **Increment 2**: US2. Re-runs become safe, which you need before running on a schedule or across many boards.
3. **Increment 3**: US3. Unattended pipeline runs get clear errors and fail safely.
4. **Polish**: Docker, README and the full quickstart pass.
