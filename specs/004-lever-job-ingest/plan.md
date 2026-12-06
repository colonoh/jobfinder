# Implementation Plan: Lever Job Ingest

**Branch**: `004-lever-job-ingest` | **Date**: 2026-12-06 | **Spec**: [spec.md](spec.md)

**Input**: Feature specification from `specs/004-lever-job-ingest/spec.md`

## Summary

Add `jobfinder.lever`. Given a `jobs.lever.co/{slug}` URL (board, job or apply page), it fetches every posting from Lever's public Postings API in one request. It validates the response at the boundary, dropping all long-form text there, then maps each posting into the existing shared job columns and saves it with `ats='lever'`. Workplace type is normalised to Ashby's `OnSite`/`Remote`/`Hybrid`. The schema doesn't change.

This is the third ATS component, which reaches the constitution's three-copy threshold. So the code that is now repeated is pulled out into `jobfinder/ats.py`:
- error types
- HTTP fetch and error mapping
- response validation
- the ingest/failure flow
- the CLI loop

`ashby.py` and `greenhouse.py` shrink to their ATS-specific parts, and their public names and messages stay the same. Details are in [research.md](research.md).

## Technical Context

**Language/Version**: Python ≥ 3.12 (unchanged)

**Primary Dependencies**: `requests` and `pydantic` v2 (unchanged; no new dependencies)

**Storage**: SQLite, schema **v2**, unchanged ([data-model.md](data-model.md))

**Testing**: `pytest` and `responses`. Opt-in live tests (`-m live`) cover 5 boards per ATS

**Target Platform**: Linux via `uv run`, Docker (`jobfinder jobfinder.lever URL`) and CI (existing workflow)

**Project Type**: Single Python package. New CLI entry point `python -m jobfinder.lever`

**Performance Goals**: A 500-job board in under 60 s (SC-004). One request; Palantir's 302 jobs are about 5.9 MB

**Constraints**: Public data only, an honest User-Agent, at least 1 s between boards (matches `Crawl-delay: 1`), 30 s timeout. No long-form text stored. Lever slugs are case-sensitive, so they aren't lowercased

**Scale/Scope**: Three ATSs, hundreds of boards, one operator

## Constitution Check

*GATE: Must pass before Phase 0 research. Re-check after Phase 1 design.*

| Principle | Status | How the plan meets it |
|---|---|---|
| 1. Spec-driven | ✅ | spec → plan done; clarify was skipped (no open questions); tasks and implementation follow |
| 2. Human reviewability | ✅ | No new dependencies. Pulling out the shared code makes the total line count *smaller*: each ATS module drops to about 110 lines of ATS-specific code, plus `ats.py` at about 80 lines |
| 3. Optimize for deletion | ✅ | The extraction happens exactly at the third occurrence, as the principle says, and as plain functions rather than a framework. Each ATS module can still be deleted on its own |
| 4. Explicit dependencies | ✅ | The `ats` helpers take `conn`, `session`, `now` and callables as parameters. No registry, no global state, nothing at import time |
| 5. Contract at the boundary | ✅ | A Lever pydantic model at the upstream boundary. Storage stays on versioned v2 with no change. The shared-column vocabulary (`workplace_type`) is documented |
| 6. Test the transformation | ✅ | Unit tests for URL parsing and `to_job_row`. Integration tests fake only HTTP (not owned); `ats.ingest`/`run_cli` are exercised through real ATS modules, never by stubbing our own code. The existing suites stay as regression checks |

**Post-design re-check (after Phase 1)**: ✅ All gates still pass. There are no violations, so Complexity Tracking is empty.

## Project Structure

### Documentation (this feature)

```text
specs/004-lever-job-ingest/
├── plan.md              # This file
├── research.md          # Phase 0
├── data-model.md        # Phase 1 (Lever mapping; no schema change)
├── quickstart.md        # Phase 1
├── contracts/
│   └── cli.md           # Lever CLI/API, shared ats helpers, compat guarantees, upstream contract
├── checklists/
│   └── requirements.md
└── tasks.md             # Phase 2 (/speckit-tasks)
```

### Source Code (repository root)

```text
src/jobfinder/
├── ats.py               # NEW: AtsError hierarchy, fetch_json, validate, ingest, run_cli
├── ashby.py             # CHANGED: uses ats helpers; keeps public names (AshbyError etc. as aliases)
├── greenhouse.py        # CHANGED: same refactor as ashby.py
├── lever.py             # NEW: URL → slug (case kept), pydantic models, to_job_row, ingest_board, main
├── db.py                # unchanged
└── schema.sql           # unchanged (v2)

tests/
├── fixtures/
│   └── lever_board.json             # NEW: trimmed real response, long-form text replaced with placeholders
├── unit/
│   ├── test_ashby.py                # unchanged (imports only, if needed)
│   ├── test_greenhouse.py           # unchanged (imports only, if needed)
│   └── test_lever.py                # NEW: URL forms, mapping, workplace normalisation, salary, no long text
└── integration/
    ├── test_ats.py                  # NEW: fetch_json/validate via faked HTTP (ingest/run_cli covered via real modules)
    ├── test_lever_ingest.py         # NEW: ingest + CLI, lifecycle, failures, same-slug isolation, 3-ATS DB
    ├── test_ingest.py               # unchanged (Ashby regression)
    ├── test_greenhouse_ingest.py    # unchanged (Greenhouse regression)
    └── test_live.py                 # CHANGED: add 5 Lever boards with SC-002 sample
```

**Structure Decision**: Stay with one module per ATS, now standing on a small shared `ats.py` of plain functions. The refactor of `ashby.py` and `greenhouse.py` is behaviour-preserving, and their existing tests prove it. README gains a Lever line. The Docker entrypoint already accepts any module.

## Complexity Tracking

No constitution violations.
