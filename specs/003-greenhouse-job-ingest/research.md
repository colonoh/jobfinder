# Research: Greenhouse Job Ingest

Findings about the Greenhouse API come from live requests made on 2026-12-04. Any decision not covered here is the same as in [spec 001 research](../001-ashby-job-ingest/research.md): libraries, testing approach and polite access.

## 1. How to read a Greenhouse job board

- **Decision**: Use Greenhouse's public Job Board API: `GET https://boards-api.greenhouse.io/v1/boards/{token}/jobs?content=true`.
- **Rationale**: Greenhouse documents this API for building public careers pages, so the data is explicitly public. One request returns every job, with no pagination. Observed behaviour:
  - Response: `{"jobs": [...], "meta": {"total": N}}`. Airbnb returned 190 jobs, and `meta.total` was 190.
  - Unknown board → HTTP **404**. Tokens are **case-insensitive** (`AIRBNB` returns 200), so they're stored lowercased.
  - Job fields: `id` (integer), `title`, `absolute_url`, `location.name`, `first_published`, `updated_at`. With `content=true` you also get `departments[].name`, `offices[].name/location` and `content` (the description HTML).
  - `absolute_url` often points to the company's own careers site (e.g. `stripe.com/jobs/...?gh_jid=...`). It's stored as is, as the posting link.
- **Alternatives considered**:
  - The plain `/jobs` list, which is light but has no departments or offices, plus the `/departments` and `/offices` endpoints joined by job ID. That's three requests and more code. Rejected: one request is simpler, and the description is dropped at the boundary as it is for Ashby. The cost is response size: about 2.7 MB for 190 jobs, so roughly 7 MB for 500, which is still well inside SC-004.
  - Scraping the board HTML, which is fragile.

## 2. Accepted board addresses (FR-001, spec Edge Cases)

- **Decision**: Accept `http(s)` URLs on these hosts and extract the token:
  - `boards.greenhouse.io/{token}[/jobs/{id}]` (classic; redirects to the newer host)
  - `job-boards.greenhouse.io/{token}[/jobs/{id}]` (newer)
  - `boards.greenhouse.io/embed/job_board?for={token}`, `…/embed/job_app?for={token}&token={id}` and the same paths on `job-boards.greenhouse.io` (embedded forms; the token comes from the `for` query parameter)

  The token is the first path segment (or `for`), lowercased. Anything else, including `job-boards.eu.greenhouse.io`, is rejected with "not a recognized Greenhouse job board URL".
- **Rationale**: These are the forms seen in job links and redirects (`boards.greenhouse.io/stripe` → 301 → `job-boards.greenhouse.io/stripe`; embedded → 301 → same). We only *parse* embedded URLs and never fetch them, which matters because `boards.greenhouse.io/robots.txt` disallows `/embed/`.
- **Alternatives considered**: Supporting EU-hosted boards (`job-boards.eu.greenhouse.io`, which uses a separate API host). Deferred: it's untested, no EU board is in the sample, and adding it later is easy.

## 3. Mapping Greenhouse jobs into the shared job format

- **Decision**:

  | Shared column | Greenhouse source |
  |---|---|
  | `ats_job_id` | `str(id)` |
  | `title` | `title` |
  | `department` | `departments[].name` joined with `", "` (all 190 Airbnb jobs had exactly one) |
  | `locations` | De-duplicated `[location.name] + offices[].location (or .name)`, order kept. 19 of 190 Airbnb jobs list more than one office |
  | `job_url` | `absolute_url` |
  | `published_at` | `first_published` |
  | `updated_at` | `updated_at` (new column, see §4) |
  | `team`, `workplace_type`, `is_remote`, `employment_type`, `compensation`, `apply_url` | NULL (not provided; spec Key Entities) |

- **Offices**: offices are folded into `locations` rather than given their own column. Office names in Greenhouse *are* places (e.g. "Barcelona, Spain"), and the frontend filters on location, so a separate column would duplicate data without adding any value. This meets FR-004, which now says office locations are saved as part of locations (confirmed 2026-12-04), with no extra column.
- **Workplace type**: some boards add a custom `metadata` field called "Workplace Type", but names and values vary from board to board. It's ignored, as the spec says.
- **Description**: the `content` field isn't declared in the validation model, so it's dropped as soon as the response is parsed (same as spec 001, research §2).

## 4. Storage schema v2 (FR-006, FR-007, FR-015)

- **Decision**: Bump the schema to **v2**:
  - `boards` gets an integer `id` primary key with `UNIQUE(ats, slug)`.
  - `jobs.board_slug` becomes `jobs.board_id` (FK).
  - `jobs.ashby_id` becomes `jobs.ats_job_id`, with `UNIQUE(board_id, ats_job_id)`.
  - A nullable `jobs.updated_at` is added.

  `connect()` creates v2 on a fresh file and **refuses** a v1 file with `RuntimeError("database is schema v1; delete it and re-run collection to rebuild at v2")`. There's no migration.
- **Rationale**: In v1, `boards.slug` alone is the primary key, so "acme" on Ashby and "acme" on Greenhouse would collide, which breaks FR-007. An integer board ID keeps every job lookup a single-column join, and makes adding a third ATS a matter of new rows rather than a new schema. No production database exists yet (spec Assumptions), so an in-place upgrade would be code and tests that protect only throwaway data. Refusing old files still meets principle 5, because the version is checked and an old file is never misread.
- **Alternatives considered**:
  - A v1→v2 migration script (a table rebuild that copies rows and keeps IDs). Rejected for now: no data is worth keeping yet, and it added a silent-data-loss risk (analysis finding F1). Revisit at the first schema change after real data exists.
  - A composite key `(ats, slug)` repeated in `jobs`. This means wider foreign keys and every query needs two columns.
  - A separate `greenhouse_jobs` table. This breaks FR-006, because the frontend would have to union the tables.
  - Prefixing slugs with the ATS (`"greenhouse:acme"`). This hides structure inside a string.

## 5. What's shared and what's duplicated (constitution principle 3)

- **Decision**:
  - **Shared** (`db.py`): `apply_board(conn, ats, slug, url, rows, now)`, `record_failure(conn, ats, slug, error, now)`, and `RunSummary`, which moves into `db.py` and is returned directly by `apply_board`. These are the storage contract, so there should be exactly one copy of them.
  - **Duplicated** in `greenhouse.py`: the 4 small exception classes, the `main()` CLI loop and the fetch error mapping. There are now two copies, which is below the constitution's limit of three. Each module stays readable on its own and can be deleted without touching the other.
  - `ashby.py` changes only to pass `"ats"` and the renamed `ats_job_id` key, and it re-exports `RunSummary`, so its public interface (contracts in spec 001) is unchanged.
- **Alternatives considered**: An `ATSAdapter` base class with a shared CLI. Rejected as premature (principle 3: "reject speculative abstractions").

## 6. Live test boards (SC-001)

- **Decision**: `stripe` (761 jobs), `anthropic` (648), `gitlab` (237), `figma` (135) and `discord` (32), all confirmed live on 2026-12-04. Stripe and Anthropic also exercise SC-004 at a real-world size.
