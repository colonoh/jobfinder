---
description: "Task list for Greenhouse Job Ingest"
---

# Tasks: Greenhouse Job Ingest

**Input**: Design documents from `specs/003-greenhouse-job-ingest/`

**Prerequisites**: [plan.md](plan.md), [spec.md](spec.md), [research.md](research.md), [data-model.md](data-model.md), [contracts/cli.md](contracts/cli.md), [quickstart.md](quickstart.md)

**Tests**: Included. Constitution principle 6 requires them, and SC-006 and SC-007 must be shown by tests. Within each phase, write the tests first and confirm they fail before implementing.

**Organization**: Phase 2 (schema v2) blocks everything, because both ATSs share storage. After it, each user story phase adds Greenhouse behaviour that can be tested on its own. Paths follow plan.md.

## Format: `[ID] [P?] [Story] Description`

- **[P]**: Can run in parallel (different files, no dependency on incomplete tasks)
- **[Story]**: US1 / US2 / US3 from spec.md

---

## Phase 1: Setup (Shared Infrastructure)

**Purpose**: Test fixture. There are no new dependencies (plan Technical Context).

- [X] T001 Create `tests/fixtures/greenhouse_board.json`: a trimmed copy of a real `GET https://boards-api.greenhouse.io/v1/boards/airbnb/jobs?content=true` response. Keep the `{"jobs": [...], "meta": {"total": 3}}` shape with 3 jobs: (a) one with ≥ 2 `offices`, where one office's `location` equals `location.name`, to test de-duplication; (b) one with `departments: []`, `offices: []`, and `first_published` and `updated_at` removed; (c) one normal job. Replace every `content` value with `"DESCRIPTION-PLACEHOLDER"`. Copyrighted text must never be committed

---

## Phase 2: Foundational (Blocking Prerequisites): Schema v2 shared by both ATSs

**Purpose**: Move storage to v2 so boards are unique per ATS (FR-007), keep Ashby working and refuse v1 files (FR-015, SC-006), and share one `apply_board` and `RunSummary`.

**⚠️ CRITICAL**: Finish this phase before starting any user story. When it's done, the full existing Ashby suite must pass.

### Tests for Phase 2 ⚠️ (write first, must fail)

- [X] T002 Update `tests/integration/test_db.py` to the v2 interface:
  - `db.apply_board(conn, "ashby", slug, url, rows, now)`.
  - `make_row` keys rows by `ats_job_id`.
  - The `job()` helper joins `boards` on `boards.id = jobs.board_id` and filters by `boards.ats` and `boards.slug`.
  - Count assertions compare against `db.RunSummary(...)` fields instead of a dict.
  - The concurrency and atomicity tests keep their meaning.
  - Extend `test_connect_creates_schema` to expect `user_version == 2`.
- [X] T003 Add to `tests/integration/test_db.py`:
  - (a) **v1 refused (FR-015, SC-006)**: create a file with `sqlite3`, run `PRAGMA user_version = 1` and a dummy table, then call `db.connect(path)`. It raises `RuntimeError` whose message contains `delete it and re-run collection`, and the file's `user_version` is still 1 with the dummy table intact.
  - (b) **Same slug on two ATSs (FR-007, SC-007)**: `apply_board` for `("ashby","acme")` with jobs 1 and 2, then for `("greenhouse","acme")` with job 1 only. Ashby's jobs are untouched (none closed), there are 2 board rows, and 3 job rows in total.
  - (c) A database with `user_version = 3` is refused with `RuntimeError`.
- [X] T004 [P] Update `tests/integration/test_ingest.py` (Ashby) so its queries go through the boards join instead of `board_slug`. No change in what it checks

### Implementation for Phase 2

- [X] T005 Rewrite `src/jobfinder/schema.sql` to v2 per data-model.md, setting `PRAGMA user_version = 2`:
  - **boards**: `data-model.md` `boards.id` (INTEGER PK), `boards.ats`, `boards.slug`, `boards.url`, `boards.last_attempt_at`, `boards.last_success_at`, `boards.last_error`, with `UNIQUE(ats, slug)`.
  - **jobs**: `data-model.md` `jobs.id`, `jobs.board_id` (FK → `boards.id`), `jobs.ats_job_id`, the listing columns unchanged from v1, new `jobs.updated_at`, and `jobs.first_seen_at`, `jobs.last_seen_at`, `jobs.closed_at`, with `UNIQUE(board_id, ats_job_id)`.
  - **Index**: a partial index on open jobs per `board_id`.

  Update the header comment to say this file is the single source of the storage contract
- [X] T006 Update `connect()` in `src/jobfinder/db.py` per the "Older databases" table in data-model.md: `SCHEMA_VERSION = 2`. Version 0 applies `schema.sql`. Version 1 raises `RuntimeError("database is schema v1; delete it and re-run collection to rebuild at v2")`. Version > 2 raises `RuntimeError` as before. Check before writing anything, so a refused file is never modified
- [X] T007 Move `RunSummary` (unchanged fields and `__str__`) from `src/jobfinder/ashby.py` into `src/jobfinder/db.py`. Change `apply_board(conn, ats, slug, url, rows, now) -> RunSummary`:
  - upsert the board on `(ats, slug)` (`data-model.md` `boards.ats`, `boards.slug`) and read back `boards.id`
  - look up and insert jobs by `(board_id, ats_job_id)` (`data-model.md` `jobs.board_id`, `jobs.ats_job_id`)
  - scope the close step to that `board_id` (SC-007)
  - return `RunSummary(slug, **counts)`

  Change `record_failure(conn, ats, slug, error, now)` to update only the row where `ats` and `slug` both match
- [X] T008 Update `src/jobfinder/ashby.py`:
  - `from jobfinder.db import RunSummary` (re-exported, so `jobfinder.ashby.RunSummary` still works)
  - `to_job_row` emits `ats_job_id` instead of `ashby_id`
  - `ingest_board` calls `db.apply_board(conn, "ashby", …)` and `db.record_failure(conn, "ashby", …)`, and returns its result directly
  - update the `ashby_id` assertion in `tests/unit/test_ashby.py` to `ats_job_id`

  No other behaviour changes (contracts in spec 001)

**Checkpoint**: `uv run pytest` is fully green. All spec 001 behaviour is intact on v2, v1 files are refused, and isolation is proven

---

## Phase 3: User Story 1 - Collect all open jobs from one Greenhouse board (Priority: P1) 🎯 MVP

**Goal**: The operator passes a Greenhouse board URL in any accepted form, and every listed job is saved in the shared format alongside Ashby jobs.

**Independent Test**: Run `ingest_board` and the CLI against the fixture with faked HTTP. You get 3 jobs with mapped fields, no description text, and a row in both the `ashby` and `greenhouse` groups after a mixed run.

### Tests for User Story 1 ⚠️ (write first, must fail)

- [X] T009 [P] [US1] Unit tests in `tests/unit/test_greenhouse.py` for `parse_board_url`. Each of these must return `discord`:
  - `https://job-boards.greenhouse.io/discord`
  - `http://boards.greenhouse.io/Discord/`
  - `https://job-boards.greenhouse.io/discord/jobs/8945798002?gh_jid=1`
  - `https://boards.greenhouse.io/embed/job_board?for=discord`
  - `https://boards.greenhouse.io/embed/job_app?for=discord&token=123`
  - `https://job-boards.greenhouse.io/embed/job_board?for=DISCORD`

  (research.md §2)
- [X] T010 [P] [US1] Unit tests in `tests/unit/test_greenhouse.py` for `parse_board` and `to_job_row`, using the fixture:
  - 3 postings are returned
  - job (a) has de-duplicated `locations` with `location.name` first and office locations after
  - job (b) has `department`, `published_at` and `updated_at` as None, and `locations` equal to `[location.name]`
  - `ats_job_id` is a string
  - `job_url` equals `absolute_url`
  - the Greenhouse-absent columns (`team`, `workplace_type`, `is_remote`, `employment_type`, `compensation`, `apply_url`) are all None
  - no value contains `DESCRIPTION-PLACEHOLDER`
- [X] T011 [P] [US1] Integration tests in `tests/integration/test_greenhouse_ingest.py`, using `responses` to serve the fixture at `https://boards-api.greenhouse.io/v1/boards/discord/jobs?content=true`:
  - (a) `ingest_board("https://boards.greenhouse.io/discord", conn, requests.Session(), now)` returns `RunSummary(slug="discord", found=3, added=3, …)`. The board row has `ats='greenhouse'` and `url='https://job-boards.greenhouse.io/discord'`. 3 open jobs. The request has a `User-Agent` starting with `jobfinder/` and `content=true`.
  - (b) An empty `{"jobs": [], "meta": {"total": 0}}` gives `found=0` and no jobs.
  - (c) Mixed ATS: also ingest the Ashby fixture (faked) into the same `conn`. A `GROUP BY boards.ats` query returns both `ashby` and `greenhouse` (US1 scenario 4).
- [X] T012 [P] [US1] CLI test in `tests/integration/test_greenhouse_ingest.py`: `main([url, "--db", str(tmp_path/"jf.db")])` with faked HTTP returns 0 and prints `discord: found=3 added=3 updated=0 unchanged=0 closed=0 reopened=0`

### Implementation for User Story 1

- [X] T013 [US1] Create `src/jobfinder/greenhouse.py` with a module docstring, the constants `API_URL = "https://boards-api.greenhouse.io/v1/boards/{slug}/jobs"`, `BOARD_HOSTS = {"boards.greenhouse.io", "job-boards.greenhouse.io"}`, `BOARD_URL = "https://job-boards.greenhouse.io/{slug}"` and `USER_AGENT = "jobfinder/0.1 (personal job search tool)"`, plus the exceptions `GreenhouseError` → `InvalidBoardUrl`, `BoardNotFound`, `FetchFailed`, `UnexpectedFormat` (contracts/cli.md). Import `RunSummary` from `jobfinder.db`
- [X] T014 [US1] Implement `parse_board_url(url) -> str` in `src/jobfinder/greenhouse.py`:
  - the host must be in `BOARD_HOSTS` and the scheme `http` or `https`
  - if the path starts with `/embed/`, the token comes from the `for` query parameter
  - otherwise the token is the first path segment
  - lowercase it (`data-model.md` `boards.slug`)
  - raise `InvalidBoardUrl("not a recognized Greenhouse job board URL")` on any failure, including a missing token
- [X] T015 [US1] Define pydantic v2 models in `src/jobfinder/greenhouse.py` (`extra="ignore"`):
  - `Named(name: str)`
  - `Office(name: str, location: str | None = None)`
  - `Job(id: int, title: str, absolute_url: str, location: Named | None = None, departments: list[Named] = [], offices: list[Office] = [], first_published: str | None = None, updated_at: str | None = None)`. **Don't declare `content`** (research.md §3).
  - `Board(jobs: list[Job])`

  Implement `parse_board(data) -> list[Job]`
- [X] T016 [US1] Implement the pure function `to_job_row(job) -> dict` in `src/jobfinder/greenhouse.py`, mapping per research.md §3 into these columns:
  - `data-model.md` `jobs.ats_job_id` (`str(id)`), `jobs.title`, `jobs.department` (names joined with `", "`, or None if empty)
  - `jobs.locations`: JSON of de-duplicated `[location.name] + [o.location or o.name for o in offices]`, with falsy values dropped and order kept
  - `jobs.job_url`, `jobs.published_at` (`first_published`), `jobs.updated_at`

  Leave every other listing column out of the row so it stays NULL
- [X] T017 [US1] Implement `fetch_board(slug, session) -> dict` in `src/jobfinder/greenhouse.py`: `GET API_URL` with `params={"content": "true"}`, the `User-Agent` header, `timeout=30`, `raise_for_status()`, and return `.json()`. US3 adds error mapping
- [X] T018 [US1] Implement `ingest_board(url, conn, session, now) -> RunSummary` in `src/jobfinder/greenhouse.py`: `parse_board_url` → `fetch_board` → `parse_board` → `to_job_row` → `db.apply_board(conn, "greenhouse", slug, BOARD_URL.format(slug=slug), rows, now)` (`data-model.md` `boards.url`, normalised)
- [X] T019 [US1] Implement `main(argv=None) -> int` plus a `__main__` guard in `src/jobfinder/greenhouse.py`, the same as `ashby.main`: `URL+`, `--db` (default `JOBFINDER_DB` or `data/jobfinder.db`), `--delay` (1.0), sleeping between boards, passing `datetime.now(UTC)`, and printing `str(summary)`. Return 0. US3 adds error handling

**Checkpoint**: `uv run python -m jobfinder.greenhouse https://job-boards.greenhouse.io/discord` saves all jobs. This is the MVP

---

## Phase 4: User Story 2 - Re-run without duplicates and keep the data current (Priority: P2)

**Goal**: Greenhouse re-runs update, close and reopen jobs exactly as Ashby does. The behaviour lives in the shared `apply_board` (T007), so this phase proves it end to end for Greenhouse.

**Independent Test**: Ingest the fixture, then a modified copy with one job removed, one added and one retitled. The counts and rows match, and a third run with the removed job restored reopens it.

### Tests for User Story 2 ⚠️

- [X] T020 [P] [US2] Integration tests in `tests/integration/test_greenhouse_ingest.py`, using faked HTTP with in-test copies of the fixture:
  - (a) the same response twice gives `added=0, unchanged=3`, and the job count stays at 3
  - (b) a retitled job gives `updated=1`, keeping `data-model.md` `jobs.id` and `jobs.first_seen_at` and advancing `jobs.last_seen_at`
  - (c) a removed job gives `closed=1`, with `jobs.closed_at` set and the row kept
  - (d) the job restored gives `reopened=1`, with `jobs.closed_at` NULL
  - (e) an Ashby board with slug `discord`, present in the same database, is untouched throughout (SC-007)

### Implementation for User Story 2

- [X] T021 [US2] If T020 exposes a Greenhouse-specific gap (for example, an unstable `ats_job_id` type or row-key order), fix it in `src/jobfinder/greenhouse.py` `to_job_row` only. The shared `src/jobfinder/db.py` must not gain any ATS-specific branches. If there's no gap, mark this task done with "no change needed" — **Done: no change needed** (T020 passed against the shared `apply_board` as-is).

**Checkpoint**: Greenhouse re-runs are idempotent and lifecycle-correct

---

## Phase 5: User Story 3 - Clear feedback when the board can't be read (Priority: P3)

**Goal**: Non-Greenhouse URLs, missing boards, network failures and bad responses each give a distinct error. Saved data is never changed.

**Independent Test**: The CLI with an Ashby URL, a 404, a connection error and malformed JSON gives specific stderr lines, exit code 1, and unchanged tables.

### Tests for User Story 3 ⚠️ (write first, must fail)

- [X] T022 [P] [US3] Unit tests in `tests/unit/test_greenhouse.py`:
  - `parse_board_url` raises `InvalidBoardUrl` for `https://jobs.ashbyhq.com/linear`, `https://job-boards.eu.greenhouse.io/x`, `https://job-boards.greenhouse.io/`, `https://boards.greenhouse.io/embed/job_board` (no `for`) and `https://example.com/careers`
  - `parse_board` raises `UnexpectedFormat` for `{"jobs": "oops"}`, a job missing `id`, a job with `id: "abc"` and `{}` (no `jobs`)
- [X] T023 [P] [US3] Integration tests in `tests/integration/test_greenhouse_ingest.py`. After one successful ingest, faked responses of (a) 404, (b) `requests.ConnectionError`, (c) 500, (d) `{"jobs": "oops"}` and (e) a non-JSON body each raise `BoardNotFound`, `FetchFailed`, `FetchFailed`, `UnexpectedFormat` and `UnexpectedFormat` respectively. In each case:
  - `jobs` rows are byte-for-byte unchanged
  - `data-model.md` `boards.last_error` is set, and `boards.last_success_at` is unchanged
  - `boards.last_attempt_at` is the new `now`

  Separately, a 404 for a never-seen board leaves 0 board rows
- [X] T024 [P] [US3] CLI tests in `tests/integration/test_greenhouse_ingest.py`:
  - `main(["https://jobs.ashbyhq.com/linear", greenhouse_url, "--db", …, "--delay", "0"])` prints `jobs.ashbyhq.com: ERROR not a recognized Greenhouse job board URL` to stderr, still processes the Greenhouse board and returns 1
  - a faked 404 for `nosuchco` prints `nosuchco: ERROR board not found (HTTP 404)`

### Implementation for User Story 3

- [X] T025 [US3] Map errors in `fetch_board` in `src/jobfinder/greenhouse.py`:
  - `requests.RequestException` → `FetchFailed("could not reach Greenhouse: …")`
  - 404 → `BoardNotFound("board not found (HTTP 404)")`
  - other non-2xx → `FetchFailed(f"could not reach Greenhouse: HTTP {code}")`
  - invalid JSON → `UnexpectedFormat("unexpected response format: body is not JSON")`

  In `parse_board`, wrap `ValidationError` as `UnexpectedFormat(f"unexpected response format: {loc}: {msg}")` from the first error, the same as Ashby
- [X] T026 [US3] In `ingest_board` in `src/jobfinder/greenhouse.py`, catch `GreenhouseError` around fetch and parse, call `db.record_failure(conn, "greenhouse", slug, str(exc), now)` (`data-model.md` `boards.last_attempt_at`, `boards.last_error`; known boards only), then re-raise. `InvalidBoardUrl` is raised before any slug exists
- [X] T027 [US3] In `main` in `src/jobfinder/greenhouse.py`, catch `GreenhouseError` for each URL and print `{name}: ERROR {message}` to stderr, where `name` is the host until `parse_board_url` succeeds and the slug after that. Continue, and return 1 if any URL failed

**Checkpoint**: All three stories work, and failures are safe

---

## Phase 6: Polish & Cross-Cutting Concerns

- [X] T028 [P] Extend `tests/integration/test_live.py` with a parametrized `@pytest.mark.live` Greenhouse test over `stripe`, `anthropic`, `gitlab`, `figma` and `discord` (research.md §6). For each board, ingest into `tmp_path`, check `found > 0` and `found == added`, and check that the open-job count equals `len(parse_board(fetch_board(slug, session)))`. **SC-002 sample**: from that same fresh fetch, pick 4 saved jobs per board at random (20 in total across the 5 boards). For each, check that the saved `title` and `job_url` equal the fresh job's `title` and `absolute_url`, and that the fresh `location.name` (when present) is in the saved `locations`. Sleep ≥ 1 s between requests (FR-014). Keep the existing Ashby live test, adapting any `board_slug` query to the v2 join
- [X] T029 [P] Change the `Dockerfile` `ENTRYPOINT` to `["python", "-m"]` so either module can be run (`docker run … jobfinder jobfinder.greenhouse URL`). This intentionally breaks the old `docker run … jobfinder URL` form (FR-015 exception)
- [X] T030 [P] Update `README.md`: add `uv run python -m jobfinder.greenhouse https://job-boards.greenhouse.io/discord`, update the Docker examples to the new entrypoint form (`jobfinder jobfinder.ashby URL` / `jobfinder jobfinder.greenhouse URL`), note that both share `data/jobfinder.db` (schema v2; a v1 file must be deleted and rebuilt), and link `specs/003-greenhouse-job-ingest/quickstart.md`
- [X] T031 Run every step in `specs/003-greenhouse-job-ingest/quickstart.md` (1–7), including the step 5 refusal check against a database created by the `main` branch code. Fix any mismatch. Confirm that `src/jobfinder/greenhouse.py` can be reviewed in one sitting (SC-008; aim for about 150 lines) and that `uv run pytest` and `uv run pytest -m live` both pass

---

## Dependencies & Execution Order

- **Setup (T001)** → **Foundational (T002–T008)** → **US1 (T009–T019)** → **US2 (T020–T021)** and **US3 (T022–T027)** → **Polish (T028–T031)**
- Within Phase 2: tests T002–T004 come first, then T005 → T006 → T007 → T008. These are sequential because they touch `db.py`, `schema.sql` and `ashby.py`.
- US2 and US3 depend only on US1 and are independent of each other. Both edit `greenhouse.py` or `test_greenhouse_ingest.py`, so run them one after the other unless you merge carefully.

## Parallel Opportunities

- **Foundational tests**: T004 alongside T002 and T003 (they're in different files; T002 and T003 share `test_db.py`)
- **US1 tests**: T009 and T010 (`test_greenhouse.py`) alongside T011 and T012 (`test_greenhouse_ingest.py`)
- **US3 tests**: T022 alongside T023 and T024
- **Polish**: T028, T029 and T030 together

```text
# Example: US1 tests in two parallel streams
Stream A: T009, T010  → tests/unit/test_greenhouse.py
Stream B: T011, T012  → tests/integration/test_greenhouse_ingest.py
```

## Implementation Strategy

1. **Schema first**: Phases 1–2. Ship-ready on its own, because Ashby keeps working on v2 and v1 files are refused with a rebuild message. Check with quickstart step 5.
2. **MVP**: Phase 3 (US1). Greenhouse boards fill the shared store. Check with quickstart steps 2–4.
3. **US2, then US3**: re-run safety (mostly proven by tests), then error handling for unattended runs.
4. **Polish**: live boards, Docker entrypoint, README, and the full quickstart pass.
