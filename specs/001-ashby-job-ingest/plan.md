# Implementation Plan: Ashby Job Ingest

**Branch**: `001-ashby-job-ingest` | **Date**: 2026-12-04 | **Spec**: [spec.md](spec.md)

**Input**: Feature specification from `specs/001-ashby-job-ingest/spec.md`

## Summary

Given a `jobs.ashbyhq.com/{slug}` URL, the component fetches every listed job from Ashby's public Job Postings API in one request, validates the response at the boundary (dropping description text there), and applies the result to a SQLite database in a single transaction. In that transaction it adds new jobs, updates changed ones, marks unseen jobs closed and reopens returning ones. It can be run as a CLI by the operator or called as a Python function by the pipeline. Details are in [research.md](research.md).

## Technical Context

**Language/Version**: Python ≥ 3.12 (Docker image `python:3.13-slim`)

**Primary Dependencies**: `requests`, `pydantic` v2. Standard library: `sqlite3`, `argparse`, `json`

**Storage**: SQLite file (default `data/jobfinder.db`), schema v1 in [contracts/schema.sql](contracts/schema.sql)

**Testing**: `pytest` and `responses` (fake HTTP). Live test is opt-in with `-m live`

**Target Platform**: Linux, run via Docker or `uv run`

**Project Type**: Single Python package with a CLI entry point (`python -m jobfinder.ashby`)

**Performance Goals**: A board of up to 500 jobs collected in under 60 s (SC-004). It's one HTTP request, so in practice it takes seconds

**Constraints**: Public data only, with an honest User-Agent, ≥ 1 s between boards and a 30 s timeout. No description text stored. Free to run

**Scale/Scope**: Hundreds of boards, tens of thousands of jobs in total, one operator

## Constitution Check

*GATE: Must pass before Phase 0 research. Re-check after Phase 1 design.*

| Principle | Status | How the plan meets it |
|---|---|---|
| 1. Spec-driven | ✅ | spec → clarify → plan done; tasks and implementation follow |
| 2. Human reviewability | ✅ | Uses existing libraries (requests, pydantic, sqlite3). About 3 source files, likely under 250 lines in total |
| 3. Optimize for deletion | ✅ | Ashby-only module with no shared ATS framework or ORM. Could be rewritten in a day |
| 4. Explicit dependencies | ✅ | `ingest_board(url, conn, session, now)`: database, HTTP and clock are all parameters. Nothing runs at import time |
| 5. Contract at the boundary | ✅ | Upstream: pydantic model plus an `apiVersion == "1"` check. Downstream: versioned `schema.sql` (`user_version = 1`) |
| 6. Test the transformation | ✅ | Unit tests for URL parsing and job mapping. Integration tests against a real SQLite file. Only Ashby HTTP is faked |

**Post-design re-check (after Phase 1)**: ✅ All gates still pass. There are no violations, so Complexity Tracking is empty.

## Project Structure

### Documentation (this feature)

```text
specs/001-ashby-job-ingest/
├── plan.md              # This file
├── research.md          # Phase 0
├── data-model.md        # Phase 1
├── quickstart.md        # Phase 1
├── contracts/
│   ├── cli.md           # CLI + Python interface, upstream Ashby contract
│   └── schema.sql       # Storage contract, version 1
├── checklists/
│   └── requirements.md
└── tasks.md             # Phase 2 (/speckit-tasks)
```

### Source Code (repository root)

```text
pyproject.toml           # deps, pytest config (live marker), uv-managed
Dockerfile               # python:3.13-slim, ENTRYPOINT python -m jobfinder.ashby
src/jobfinder/
├── __init__.py
├── ashby.py             # URL → slug, fetch, pydantic models, job mapping, ingest_board, CLI main
├── db.py                # connect(path) applies schema; apply_board(conn, slug, url, jobs, now) → counts
└── schema.sql           # copy of contracts/schema.sql (single source shipped with package)

tests/
├── fixtures/
│   └── ashby_board.json # trimmed real response, descriptions replaced with placeholders
├── unit/
│   └── test_ashby.py    # URL parsing, mapping, locations dedupe, unlisted skipped, bad format
└── integration/
    ├── test_db.py       # upsert, close/reopen, atomicity, concurrency, no description stored
    └── test_ingest.py   # ingest_board + CLI with faked HTTP (200 / 404 / timeout / bad JSON)
```

**Structure Decision**: A single package under `src/jobfinder/`. The Ashby logic and the database logic are in separate files, so future ATS components (e.g. `greenhouse.py`) can reuse `db.py` and the `jobs` table without a shared abstraction. There's no separate `cli/`, `models/` or `services/` layer: the CLI is a `main()` inside `ashby.py` (principle 3: inline until it hurts).

## Complexity Tracking

No constitution violations.
