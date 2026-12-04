# Data Model: Greenhouse Job Ingest (storage schema v2)

This replaces schema v1 from [spec 001](../001-ashby-job-ingest/data-model.md). The DDL lives in `src/jobfinder/schema.sql`, which is the only copy (see the plan's Structure Decision). All timestamps are ISO-8601 text. Changes from v1 are marked **(v2)**.

## boards

One row per job board on any ATS (spec entity: Job Board).

| Column | Type | Rules |
|---|---|---|
| `id` **(v2)** | INTEGER PK | Internal ID, stable across runs |
| `ats` | TEXT NOT NULL | `'ashby'` or `'greenhouse'` |
| `slug` | TEXT NOT NULL | Lowercased board identifier (Ashby slug or Greenhouse token) |
| `url` | TEXT NOT NULL | Normalised: `https://jobs.ashbyhq.com/{slug}` or `https://job-boards.greenhouse.io/{slug}` |
| `last_attempt_at` | TEXT NOT NULL | Set on every run against a known board |
| `last_success_at` | TEXT NULL | Set only when a run commits |
| `last_error` | TEXT NULL | Last failure message; cleared on success |

**Unique** `(ats, slug)` **(v2)**. The same slug on two ATSs gives two boards (FR-007).

## jobs

One row per posting, in the shared format for all ATSs (spec entity: Job, FR-006).

| Column | Type | Ashby source | Greenhouse source |
|---|---|---|---|
| `id` | INTEGER PK | (internal, stable) | (internal, stable) |
| `board_id` **(v2)** | INTEGER NOT NULL FK → boards.id | | |
| `ats_job_id` **(v2, was `ashby_id`)** | TEXT NOT NULL | `id` | `str(id)` |
| `title` | TEXT NOT NULL | `title` | `title` |
| `department` | TEXT NULL | `department` | `departments[].name` joined `", "` |
| `team` | TEXT NULL | `team` | NULL |
| `locations` | TEXT NOT NULL (JSON array) | `location` + `secondaryLocations` | `location.name` + `offices[].location` (or `.name`) |
| `workplace_type` | TEXT NULL | `workplaceType` | NULL |
| `is_remote` | INTEGER NULL | `isRemote` | NULL |
| `employment_type` | TEXT NULL | `employmentType` | NULL |
| `compensation` | TEXT NULL | `compensationTierSummary` | NULL |
| `job_url` | TEXT NOT NULL | `jobUrl` | `absolute_url` |
| `apply_url` | TEXT NULL | `applyUrl` | NULL |
| `published_at` | TEXT NULL | `publishedAt` | `first_published` |
| `updated_at` **(v2)** | TEXT NULL | NULL | `updated_at` |
| `first_seen_at` | TEXT NOT NULL | set on insert, never changed | same |
| `last_seen_at` | TEXT NOT NULL | set every successful run that lists the job | same |
| `closed_at` | TEXT NULL | NULL means open | same |

**Unique** `(board_id, ats_job_id)` **(v2)**. `locations` is de-duplicated with order kept. Rules that apply to both ATSs:
- No description text is ever stored (FR-004).
- Fields the source leaves out are NULL.

Querying jobs by ATS and board slug requires a join: `jobs JOIN boards ON boards.id = jobs.board_id`.

The job lifecycle (open → closed → reopened) and the run summary are unchanged from spec 001. The close step is scoped to `board_id`, so it can never touch another ATS's board with the same slug (SC-007).

## Older databases (FR-015, SC-006)

There's no upgrade path. `connect()` checks `PRAGMA user_version`:

| Version | Action |
|---|---|
| 0 (new file) | Apply `schema.sql` (v2) |
| 2 | Open normally |
| 1 | Raise `RuntimeError("database is schema v1; delete it and re-run collection to rebuild at v2")` |
| > 2 | Raise `RuntimeError` (newer than supported), as in v1 |

The reason is in research.md §4: no production data existed when v2 was introduced.
