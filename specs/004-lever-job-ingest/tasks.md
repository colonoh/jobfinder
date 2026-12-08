---
description: "Task list for Lever Job Ingest"
---

# Tasks: Lever Job Ingest

**Input**: Design documents from `specs/004-lever-job-ingest/`

**Prerequisites**: [plan.md](plan.md), [spec.md](spec.md), [research.md](research.md), [data-model.md](data-model.md), [contracts/cli.md](contracts/cli.md), [quickstart.md](quickstart.md)

**Tests**: Included. Constitution principle 6 requires them, and SC-006 and SC-007 must be shown by tests. Within each phase, write the tests first and confirm they fail before implementing. The existing Ashby and Greenhouse suites are the regression check for the refactor and **must not be edited**, except for imports if one is ever needed.

**Organization**: Phase 2 extracts the shared `jobfinder/ats.py` and moves Ashby and Greenhouse onto it, which blocks Lever. After that, each user story phase adds Lever behaviour that can be tested on its own.

## Format: `[ID] [P?] [Story] Description`

- **[P]**: Can run in parallel (different files, no dependency on incomplete tasks)
- **[Story]**: US1 / US2 / US3 from spec.md

---

## Phase 1: Setup (Shared Infrastructure)

- [X] T001 [P] Create `tests/fixtures/lever_board.json`: a trimmed copy of a real `GET https://api.lever.co/v0/postings/zoox?mode=json` response (a JSON **list**) with 3 postings:
  - (a) one with `salaryRange`, `workplaceType: "onsite"` and ≥ 2 `categories.allLocations`, where one of them equals `categories.location` (to test de-duplication)
  - (b) one with `workplaceType: "unspecified"`, no `salaryRange`, `categories.team` and `categories.commitment` removed, and `createdAt` removed
  - (c) one with `workplaceType: "hybrid"`

  Replace the value of every long-form field (`description`, `descriptionPlain`, `descriptionBody`, `descriptionBodyPlain`, `opening`, `openingPlain`, `additional`, `additionalPlain`, `salaryDescription`, `salaryDescriptionPlain`, and each `lists[].content`) with `"DESCRIPTION-PLACEHOLDER"`. Copyrighted text must never be committed

---

## Phase 2: Foundational (Blocking Prerequisites): shared `jobfinder.ats`, Ashby and Greenhouse moved onto it

**Purpose**: Extract the code now duplicated across ATS modules (research.md §4) without changing Ashby or Greenhouse behaviour (FR-015, SC-006).

**⚠️ CRITICAL**: Finish this phase before starting any user story. At the end, the unmodified Ashby and Greenhouse suites must pass.

- [X] T002 Write `tests/integration/test_ats.py` (it must fail first) against the contract in contracts/cli.md. Only HTTP, which we don't own, is faked with `responses`; no code of ours is stubbed (constitution principle 6):
  - (a) `fetch_json`: a 200 with a JSON body returns the parsed value and sends the `User-Agent` and the params. 404 → `BoardNotFound("board not found (HTTP 404)")`. 500 → `FetchFailed` whose message starts with `could not reach Src:`. A `requests.ConnectionError` → `FetchFailed`. A non-JSON body → `UnexpectedFormat("unexpected response format: body is not JSON")`.
  - (b) `validate(list[SomeModel], bad)`, where `SomeModel` is a tiny pydantic model defined in the test as test data, not a stand-in for project code: raises `UnexpectedFormat` whose message starts with `unexpected response format:` and names the field location.

  `ats.ingest` (failure recording, all-or-nothing) and `ats.run_cli` (summary and error lines, exit codes, v1 refusal) are tested through the real ATS modules with only HTTP faked: by the existing, unmodified Ashby and Greenhouse suites (Phase 2 checkpoint), and for Lever by T007 and T015
- [X] T003 Create `src/jobfinder/ats.py` per contracts/cli.md:
  - `USER_AGENT`
  - `AtsError` with the subclasses `InvalidBoardUrl`, `BoardNotFound`, `FetchFailed`, `UnexpectedFormat`
  - `fetch_json(url, params, session, source)`
  - `validate(type_, data)` using `pydantic.TypeAdapter`
  - `ingest(conn, ats, slug, board_url, now, collect)`
  - `run_cli(argv, *, prog, source, parse_board_url, ingest_board)`

  Move the logic over from the current `ashby.py`/`greenhouse.py` `fetch_board`, `parse_board` error wrapping, `ingest_board` failure handling and `main`, keeping every message byte-for-byte except for the `source` label. No module-level side effects
- [X] T004 Refactor `src/jobfinder/ashby.py` onto `ats`:
  - `AshbyError = ats.AtsError`, and re-export `InvalidBoardUrl`, `BoardNotFound`, `FetchFailed`, `UnexpectedFormat` from `jobfinder.ats`
  - `fetch_board` → `ats.fetch_json(API_URL.format(slug=slug), {"includeCompensation": "true"}, session, "Ashby")`
  - `parse_board` → `ats.validate(Board, data).jobs`, then the `isListed` filter
  - `ingest_board` → `ats.ingest(conn, "ashby", slug, board_url, now, lambda: [to_job_row(p) for p in parse_board(fetch_board(slug, session))])`
  - `main` → `ats.run_cli(argv, prog="python -m jobfinder.ashby", source="Ashby", parse_board_url=parse_board_url, ingest_board=ingest_board)`

  Remove the imports that are no longer used. Keep `parse_board_url`, the models and `to_job_row` unchanged
- [X] T005 Refactor `src/jobfinder/greenhouse.py` onto `ats` the same way as T004: `GreenhouseError = ats.AtsError`, params `{"content": "true"}`, source `"Greenhouse"`, ats `"greenhouse"`. Keep `parse_board_url`, the models and `to_job_row` unchanged

**Checkpoint**: `uv run pytest` is fully green, and `git diff --stat tests/` shows no changes to the existing Ashby or Greenhouse test files (SC-006). Also run `uv run pytest -m live -k "ashby or greenhouse"` once to confirm against the real APIs

---

## Phase 3: User Story 1 - Collect all open jobs from one Lever board (Priority: P1) 🎯 MVP

**Goal**: The operator passes a Lever board, job or apply URL, and every posting is saved in the shared format next to Ashby and Greenhouse jobs.

**Independent Test**: `ingest_board` and the CLI against the fixture with faked HTTP give 3 mapped jobs, no long-form text, and `ashby`, `greenhouse` and `lever` groups in one database.

### Tests for User Story 1 ⚠️ (write first, must fail)

- [X] T006 [P] [US1] Unit tests in `tests/unit/test_lever.py`:
  - **(a) URL forms.** `parse_board_url` returns `ro` for `https://jobs.lever.co/ro`, `http://jobs.lever.co/ro/`, `https://jobs.lever.co/ro/0b2e5a1c-1111-2222-3333-444455556666`, `https://jobs.lever.co/ro/0b2e5a1c-1111-2222-3333-444455556666/apply` and `https://jobs.lever.co/ro?lever-source=x`. It returns `MatchGroup` for `https://jobs.lever.co/MatchGroup`, because case is kept.
  - **(b) Mapping, using the fixture.** `parse_board` returns 3 postings. Then `to_job_row`:
    - job (a): `locations` de-duplicated with `categories.location` first; `workplace_type == "OnSite"`; `compensation` matches `"{currency} {min:,} – {max:,} ({interval})"`, and a copy with `interval` removed gives `"{currency} {min:,} – {max:,}"` with no parentheses
    - job (b): `workplace_type`, `team`, `employment_type`, `compensation` and `published_at` are all None
    - job (c): `workplace_type == "Hybrid"`
    - every row: `published_at` is ISO-8601 UTC converted from `createdAt` ms; `job_url`/`apply_url` equal `hostedUrl`/`applyUrl`; `is_remote` and `updated_at` are None
    - no value in any row contains `DESCRIPTION-PLACEHOLDER`
- [X] T007 [P] [US1] Integration tests in `tests/integration/test_lever_ingest.py`, using `responses` to serve the fixture at `https://api.lever.co/v0/postings/zoox?mode=json`:
  - (a) `ingest_board(f"https://jobs.lever.co/zoox/{first_id}/apply", conn, requests.Session(), now)`, where `first_id` is the fixture's first posting `id`, returns `RunSummary(slug="zoox", found=3, added=3, …)`. The board row has `ats='lever'` and `url='https://jobs.lever.co/zoox'`. The request has a `User-Agent` starting with `jobfinder/` and `mode=json`.
  - (b) `[]` gives `found=0`.
  - (c) Faked ingests of the Ashby, Greenhouse and Lever fixtures into one `conn` give exactly the groups `{"ashby": 3, "greenhouse": 3, "lever": 3}` from a `GROUP BY boards.ats` query (US1 scenario 4).
  - (d) CLI: `main([url, "--db", …])` returns 0 and prints `zoox: found=3 added=3 updated=0 unchanged=0 closed=0 reopened=0`.

### Implementation for User Story 1

- [X] T008 [US1] Create `src/jobfinder/lever.py` with a module docstring, the constants `API_URL = "https://api.lever.co/v0/postings/{slug}"`, `BOARD_HOST = "jobs.lever.co"` and `BOARD_URL = "https://jobs.lever.co/{slug}"` (`data-model.md` `boards.url`), plus `LeverError = ats.AtsError` and the re-exported exception names. Implement `parse_board_url(url) -> str`: the scheme must be `http(s)`, the host must equal `BOARD_HOST`, and the slug is the first path segment **with its case kept** (`data-model.md` `boards.slug`). Otherwise raise `InvalidBoardUrl("not a recognized Lever job board URL")`
- [X] T009 [US1] In `src/jobfinder/lever.py`, define pydantic models (`extra="ignore"`):
  - `Categories(team: str | None = None, department: str | None = None, location: str | None = None, commitment: str | None = None, allLocations: list[str] = [])`
  - `SalaryRange(min: float | None = None, max: float | None = None, currency: str | None = None, interval: str | None = None)`
  - `Posting(id: str, text: str, hostedUrl: str, applyUrl: str | None = None, categories: Categories = Categories(), workplaceType: str | None = None, createdAt: int | None = None, salaryRange: SalaryRange | None = None)`

  **Declare no long-form fields** (`data-model.md` "Never stored"). Implement `parse_board(data) -> list[Posting]` as `ats.validate(list[Posting], data)`
- [X] T010 [US1] Implement the pure function `to_job_row(p: Posting) -> dict` in `src/jobfinder/lever.py`, filling these Lever columns per data-model.md:
  - `data-model.md` `jobs.ats_job_id`, `jobs.title`, `jobs.team`, `jobs.department`
  - `jobs.locations` (JSON, de-duplicated, empty values dropped)
  - `jobs.workplace_type` (via a module-level `WORKPLACE = {"onsite": "OnSite", "remote": "Remote", "hybrid": "Hybrid"}` mapping, or None)
  - `jobs.employment_type` (commitment as given)
  - `jobs.compensation` (per the `data-model.md` `jobs.compensation` rule; numbers formatted with `:,` after converting whole floats to int)
  - `jobs.job_url`, `jobs.apply_url`
  - `jobs.published_at` (`datetime.fromtimestamp(createdAt / 1000, UTC).isoformat()` or None)

  Leave out `jobs.is_remote` and `jobs.updated_at` so they stay NULL
- [X] T011 [US1] In `src/jobfinder/lever.py`, implement:
  - `fetch_board(slug, session)` → `ats.fetch_json(API_URL.format(slug=slug), {"mode": "json"}, session, "Lever")`
  - `ingest_board(url, conn, session, now)` → `ats.ingest(conn, "lever", slug, BOARD_URL.format(slug=slug), now, lambda: [...])` (`data-model.md` `boards.ats` = `'lever'`)
  - `main(argv=None)` → `ats.run_cli(..., prog="python -m jobfinder.lever", source="Lever", ...)`
  - an `if __name__ == "__main__"` guard

**Checkpoint**: `uv run python -m jobfinder.lever https://jobs.lever.co/ro` saves all postings. This is the MVP

---

## Phase 4: User Story 2 - Re-run without duplicates and keep the data current (Priority: P2)

**Goal**: Lever re-runs follow the shared lifecycle, and boards with the same name on other ATSs are never touched.

**Independent Test**: Run the fixture, a re-run, a retitled copy, a copy with one job removed and the original again. Each step gives the expected counts, and an Ashby board with the same name is unchanged.

- [X] T012 [P] [US2] Integration test in `tests/integration/test_lever_ingest.py`. First ingest the Ashby fixture under the Ashby board name `zoox`. Then ingest the Lever fixture through these steps:
  - initial run: `added=3`
  - same payload: `added=0, unchanged=3`
  - retitled job: `updated=1`, with `data-model.md` `jobs.id` and `jobs.first_seen_at` kept and `jobs.last_seen_at` advanced
  - one job removed: `closed=1`, `jobs.closed_at` set
  - original payload again: `reopened=1`, `jobs.closed_at` NULL

  The Ashby `zoox` jobs must be byte-for-byte unchanged throughout (SC-007)
- [X] T013 [US2] If T012 shows a Lever-specific gap, fix it only in `src/jobfinder/lever.py` `to_job_row`. Neither `db.py` nor `ats.py` may gain ATS-specific branches. If there's no gap, mark the task done with "no change needed" — **Done: no change needed** (T012 passed as-is).

---

## Phase 5: User Story 3 - Clear feedback when the board can't be read (Priority: P3)

**Goal**: Distinct, clear errors with saved data left untouched. Most of this comes from `ats` (Phase 2); this phase proves it for Lever.

**Independent Test**: The CLI with a Greenhouse URL, a 404, a wrong-case slug, a connection error and bad JSON gives specific stderr lines, exit code 1, and unchanged tables.

- [X] T014 [P] [US3] Unit tests in `tests/unit/test_lever.py`:
  - `parse_board_url` raises `InvalidBoardUrl` for `https://job-boards.greenhouse.io/discord`, `https://jobs.eu.lever.co/x`, `https://jobs.lever.co/` and `https://example.com/careers`
  - `parse_board` raises `UnexpectedFormat` for `{"ok": False}` (not a list), a posting missing `id`, a posting with `createdAt: "yesterday"` and `"oops"`
- [X] T015 [P] [US3] Integration tests in `tests/integration/test_lever_ingest.py`. After one successful ingest, faked responses of 404, `requests.ConnectionError`, 500, `{"ok": false}` and a non-JSON body each raise the right exception. `jobs` stays byte-for-byte unchanged, `data-model.md` `boards.last_error` is set, `boards.last_success_at` is unchanged, and `boards.last_attempt_at` is the new `now`. Also:
  - a 404 for a never-seen board leaves 0 board rows
  - CLI: a Greenhouse URL followed by a Lever URL prints `job-boards.greenhouse.io: ERROR not a recognized Lever job board URL`, still processes the Lever board and returns 1
  - CLI: a faked 404 for `RO` prints `RO: ERROR board not found (HTTP 404)`
- [X] T016 [US3] If T014 or T015 fails, fix it in `src/jobfinder/lever.py`, or in `src/jobfinder/ats.py` only if the fix is ATS-neutral (and then rerun the Ashby and Greenhouse suites). If both pass as-is, mark the task done with "no change needed" — **Done: no change needed** (T014 and T015 passed as-is).

---

## Phase 6: Polish & Cross-Cutting Concerns

- [X] T017 [P] Extend `tests/integration/test_live.py` with a parametrized `@pytest.mark.live` Lever test over `palantir`, `zoox`, `spotify`, `matchgroup` and `ro` (research.md §5), the same as the Greenhouse one:
  - SC-001: `found > 0`, `found == added`, and the open-job count equals `len(parse_board(fetch_board(slug, session)))` from a fresh fetch
  - SC-002: 4 random jobs per board, where `title == text`, `job_url == hostedUrl`, and `categories.location` (if set) is in `locations`
  - sleep ≥ 1 s between requests (FR-014, `Crawl-delay: 1`)
- [X] T018 [P] Update `README.md`: retitle the section "Collecting jobs (Ashby, Greenhouse and Lever)", and add a `uv run python -m jobfinder.lever https://jobs.lever.co/ro` example, a Docker example (`jobfinder jobfinder.lever …`) and a link to `specs/004-lever-job-ingest/quickstart.md`. Note that Lever board names are case-sensitive
- [X] T019 Run every step in `specs/004-lever-job-ingest/quickstart.md` (1–6) and fix any mismatch. Report `wc -l src/jobfinder/*.py` before and after this feature. SC-008 asks for `lever.py` to be reviewable in one sitting (about 110 lines), and the plan expects the total to shrink or stay flat for Ashby and Greenhouse. Confirm that `uv run pytest` and `uv run pytest -m live` both pass

---

## Dependencies & Execution Order

- **Setup (T001)** → **Foundational (T002–T005)** → **US1 (T006–T011)** → **US2 (T012–T013)** and **US3 (T014–T016)** → **Polish (T017–T019)**
- Within Phase 2: T002 comes first (it must fail), then T003 → T004 → T005. Run the full suite after T004 and again after T005.
- Within US1: tests T006 and T007 come first, then T008 → T009 → T010 → T011, all in `lever.py`.
- US2 and US3 depend only on US1 and are independent of each other. They share `test_lever_ingest.py`, so append to it one after the other.

## Parallel Opportunities

- **Setup**: T001 alongside T002 (different files)
- **US1 tests**: T006 (`test_lever.py`) alongside T007 (`test_lever_ingest.py`)
- **US2/US3 tests**: T012 and T015 are in the same file, so run them in sequence. T014 (`test_lever.py`) can run alongside either
- **Polish**: T017 and T018 together

```text
# Example: US1 tests in two parallel streams
Stream A: T006 → tests/unit/test_lever.py
Stream B: T007 → tests/integration/test_lever_ingest.py
```

## Implementation Strategy

1. **Refactor first**: Phases 1–2. Ship-ready on its own: there's less code and Ashby and Greenhouse behave identically, which their untouched suites prove.
2. **MVP**: Phase 3 (US1). Lever boards fill the shared store. Check with quickstart steps 2–4.
3. **US2, then US3**: these are mostly proof by test, because the lifecycle and errors are shared.
4. **Polish**: live boards, README, and the full quickstart pass with line counts.
