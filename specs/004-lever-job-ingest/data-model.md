# Data Model: Lever Job Ingest

**There's no schema change.** Lever jobs are stored in storage schema **v2** exactly as defined in [spec 003 data-model.md](../003-greenhouse-job-ingest/data-model.md) and `src/jobfinder/schema.sql`, with `boards.ats = 'lever'`. This document covers only what's specific to Lever.

## boards (Lever rows)

| Column | Lever rule |
|---|---|
| `ats` | `'lever'` |
| `slug` | First path segment of the board URL, **case kept**, because Lever slugs are case-sensitive (research.md §1). `(ats, slug)` stays unique |
| `url` | `https://jobs.lever.co/{slug}` |

All other `boards` columns behave as in spec 003.

## jobs (Lever rows)

| Column | Lever source / rule |
|---|---|
| `ats_job_id` | `id` (UUID string) |
| `title` | `text` (required) |
| `team` | `categories.team` |
| `department` | `categories.department` |
| `locations` | JSON array: de-duplicated `[categories.location] + categories.allLocations`, with empty values dropped and order kept |
| `workplace_type` | `OnSite` / `Remote` / `Hybrid` mapped from `onsite` / `remote` / `hybrid`. NULL for `unspecified` or missing |
| `is_remote` | NULL |
| `employment_type` | `categories.commitment` as given (free text) |
| `compensation` | `"{currency} {min:,} – {max:,} ({interval})"` from `salaryRange`. NULL unless `currency`, `min` and `max` are all present. The ` ({interval})` part is left out when `interval` is missing |
| `job_url` | `hostedUrl` (required) |
| `apply_url` | `applyUrl` |
| `published_at` | `createdAt` epoch milliseconds → ISO-8601 UTC (e.g. `2026-11-29T03:38:48.947000+00:00`) |
| `updated_at` | NULL |

Lifecycle columns (`first_seen_at`, `last_seen_at`, `closed_at`) and the run summary behave as in spec 003.

**Never stored**: `description*`, `descriptionBody*`, `opening*`, `lists`, `additional*` and `salaryDescription*`. The validation model doesn't declare them (FR-004).

## Shared-column vocabulary (clarifies FR-006 across ATSs)

| Column | Cross-ATS rule |
|---|---|
| `workplace_type` | Canonical values `OnSite`, `Remote` and `Hybrid` (Ashby's spelling). Every ATS component maps to these or leaves NULL |
| `employment_type` | Source text as given. **Not** normalised across ATSs: Ashby uses `FullTime`, Lever uses e.g. `Full-time`. Consumers that need a common value should map it themselves |
| `compensation` | Human-readable summary text. The format varies by ATS |
