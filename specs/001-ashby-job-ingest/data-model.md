# Data Model: Ashby Job Ingest

Storage is SQLite, schema version **1** (`PRAGMA user_version`). The full DDL lives in [contracts/schema.sql](contracts/schema.sql). All timestamps are ISO-8601 UTC text.

## boards

One row per Ashby job board (spec entity: Job Board).

| Column | Type | Rules |
|---|---|---|
| `slug` | TEXT PK | Lowercased first path segment of the board URL, e.g. `ashby` |
| `ats` | TEXT | Always `'ashby'` for this component (lets other ATS components share the table) |
| `url` | TEXT | Board URL as last given, normalised to `https://jobs.ashbyhq.com/{slug}` |
| `last_attempt_at` | TEXT | Set on every run |
| `last_success_at` | TEXT NULL | Set only when a run commits |
| `last_error` | TEXT NULL | Message from the last failed run; cleared on success |

## jobs

One row per posting (spec entity: Job). Unique on `(board_slug, ashby_id)`.

| Column | Type | Source (Ashby field) / rules |
|---|---|---|
| `id` | INTEGER PK | Internal id, stable across runs |
| `board_slug` | TEXT FK → boards.slug | |
| `ashby_id` | TEXT | `id` (UUID) |
| `title` | TEXT NOT NULL | `title` |
| `department` | TEXT NULL | `department` |
| `team` | TEXT NULL | `team` |
| `locations` | TEXT (JSON array) | `[location] + secondaryLocations[].location`, de-duplicated, order kept |
| `workplace_type` | TEXT NULL | `workplaceType` (`OnSite` / `Remote` / `Hybrid`) |
| `is_remote` | INTEGER (0/1) NULL | `isRemote` |
| `employment_type` | TEXT NULL | `employmentType` (`FullTime`, `PartTime`, `Intern`, `Contract`, `Temporary`) |
| `compensation` | TEXT NULL | `compensation.compensationTierSummary` |
| `job_url` | TEXT NOT NULL | `jobUrl` |
| `apply_url` | TEXT NULL | `applyUrl` |
| `published_at` | TEXT NULL | `publishedAt` |
| `first_seen_at` | TEXT NOT NULL | Set on insert, never changed |
| `last_seen_at` | TEXT NOT NULL | Set every run in which the job is listed |
| `closed_at` | TEXT NULL | NULL means **open**. Set when a successful run doesn't see the job |

**Never stored**: `descriptionHtml` and `descriptionPlain`. The parsing model doesn't declare them (spec FR-004, clarification 2026-12-03).

Fields the API leaves out are stored as NULL, not made up (spec US1 scenario 2). Jobs with `isListed = false` are skipped.

## Job lifecycle

```text
          seen in successful run
 (new) ─────────────────────────────▶ OPEN  (closed_at = NULL)
                                       │  ▲
   not seen in a successful run        │  │ seen again in a successful run
   → closed_at = run time              ▼  │ → closed_at = NULL
                                      CLOSED
```

A failed run (network error, 404, invalid response) changes no `jobs` rows. It only updates `boards.last_attempt_at` and `last_error`.

## Run summary (spec entity: Run Summary)

This isn't stored. Each run prints one summary line, and when called from Python it's returned as a value:

`board, found, added, updated, unchanged, closed, reopened` on success, or `board, error` on failure.
