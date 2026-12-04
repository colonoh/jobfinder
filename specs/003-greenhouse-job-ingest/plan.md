# Implementation Plan: Greenhouse Job Ingest

**Branch**: `003-greenhouse-job-ingest` | **Date**: 2026-12-04 | **Spec**: [spec.md](spec.md)

**Input**: Feature specification from `specs/003-greenhouse-job-ingest/spec.md`

## Summary

A new `jobfinder.greenhouse` module mirrors `jobfinder.ashby`. It takes a Greenhouse board URL in any of its address forms, fetches every job from Greenhouse's public Job Board API in one request, validates the response at the boundary (dropping description text there), maps it into the shared job columns and saves it through the shared `db.apply_board`.

To let both ATSs share one store without collisions, storage moves to **schema v2**:
- boards get an integer ID and are unique per `(ats, slug)`
- `jobs.ashby_id` becomes `ats_job_id`
- a nullable `updated_at` column is added

Old v1 databases are refused with a clear "delete and rebuild" message rather than migrated, because no production data exists yet. Ashby's public behaviour is unchanged. Details are in [research.md](research.md).

## Technical Context

**Language/Version**: Python ≥ 3.12 (unchanged)

**Primary Dependencies**: `requests` and `pydantic` v2 (unchanged; no new dependencies)

**Storage**: SQLite, schema **v2** ([data-model.md](data-model.md)). v1 files are refused with a rebuild message (no migration; no production data exists)

**Testing**: `pytest` and `responses`. Opt-in live tests (`-m live`) run against 5 Greenhouse and 5 Ashby boards

**Target Platform**: Linux via `uv run`, Docker or CI (the existing GitHub Actions `tests` workflow)

**Project Type**: Single Python package. New CLI entry point `python -m jobfinder.greenhouse`

**Performance Goals**: A 500-job board collected in under 60 s (SC-004). One request of about 7 MB at that size

**Constraints**: Public data only, an honest User-Agent, at least 1 s between boards, 30 s timeout. No description text stored. Embedded board URLs are parsed but never fetched (robots.txt)

**Scale/Scope**: Hundreds of boards across two ATSs, tens of thousands of jobs, one operator

## Constitution Check

*GATE: Must pass before Phase 0 research. Re-check after Phase 1 design.*

| Principle | Status | How the plan meets it |
|---|---|---|
| 1. Spec-driven | ✅ | spec → plan done; clarify was skipped because there were no open questions; tasks and implementation follow |
| 2. Human reviewability | ✅ | No new dependencies. One new module of about 150 lines. No migration code |
| 3. Optimize for deletion | ✅ | `greenhouse.py` stands alone and could be deleted without touching Ashby. No adapter framework. Exceptions and the CLI loop are duplicated (2 copies, below the limit of 3) |
| 4. Explicit dependencies | ✅ | `ingest_board(url, conn, session, now)`, the same injection pattern as Ashby. Nothing runs at import time |
| 5. Contract at the boundary | ✅ | Upstream: a pydantic model of the Greenhouse response. Downstream: the schema version bumps to 2, and older versions are detected and refused, never misread. `RunSummary` and `apply_board` stay in `db.py` as the single shared contract |
| 6. Test the transformation | ✅ | Unit tests for URL parsing and job mapping. Integration tests for storage, v1 refusal and HTTP failures. Only Greenhouse HTTP is faked |

**Post-design re-check (after Phase 1)**: ✅ All gates still pass. The v2 schema change is required by FR-007 and is versioned per principle 5, so it isn't a violation. Complexity Tracking is empty.

## Project Structure

### Documentation (this feature)

```text
specs/003-greenhouse-job-ingest/
├── plan.md              # This file
├── research.md          # Phase 0
├── data-model.md        # Phase 1 (schema v2; v1 refused)
├── quickstart.md        # Phase 1
├── contracts/
│   └── cli.md           # CLI, Python API, shared db functions, upstream Greenhouse contract
├── checklists/
│   └── requirements.md
└── tasks.md             # Phase 2 (/speckit-tasks)
```

### Source Code (repository root)

```text
src/jobfinder/
├── ashby.py                  # CHANGED: pass ats="ashby", key rows by ats_job_id, import RunSummary from db
├── greenhouse.py             # NEW: URL → token, fetch, pydantic models, to_job_row, ingest_board, CLI main
├── db.py                     # CHANGED: v2 connect (refuses v1), apply_board/record_failure take `ats`, RunSummary moves here
└── schema.sql                # CHANGED: v2 (single source of truth for the storage contract)

tests/
├── fixtures/
│   ├── ashby_board.json              # unchanged
│   └── greenhouse_board.json         # NEW: trimmed real response, `content` replaced with placeholders
├── unit/
│   ├── test_ashby.py                 # unchanged
│   └── test_greenhouse.py            # NEW: URL forms, mapping, offices→locations, no description
└── integration/
    ├── test_db.py                    # CHANGED: calls take `ats`; NEW: v1 refused, same-slug-two-ATS isolation
    ├── test_ingest.py                # CHANGED only if queries use board_slug (→ join on boards)
    ├── test_greenhouse_ingest.py     # NEW: ingest_board + CLI with faked HTTP (200/404/500/conn error/bad JSON)
    └── test_live.py                  # CHANGED: add 5 Greenhouse boards
```

**Structure Decision**: Keep the single package and add one sibling module per ATS. Shared storage stays in `db.py`. `src/jobfinder/schema.sql` is the only copy of the storage DDL, which fixes the duplication finding D1 from spec 001's analysis: this feature's docs link to it rather than copying it, and spec 001's `contracts/schema.sql` stays as the historical v1 record. README gains a Greenhouse usage line.

## Complexity Tracking

No constitution violations.
