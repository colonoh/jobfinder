# Quickstart: Ashby Job Ingest

How to check that the feature works end to end. The interface is described in [contracts/cli.md](contracts/cli.md) and the tables in [data-model.md](data-model.md).

## Prerequisites

- `uv` (local runs) or Docker
- Internet access to `api.ashbyhq.com` (live checks only)

## Setup

```bash
uv sync                       # local
docker build -t jobfinder .   # or Docker
```

## 1. Automated tests (offline)

```bash
uv run pytest                 # unit + integration, no network
uv run pytest -m live         # optional: 5 real boards (ashby, openai, notion, ramp, linear)
```

Expected: all tests pass. Among them, the integration suite must cover: re-running without duplicates, closing and reopening jobs, a failed fetch leaving jobs untouched, two runs at once, and no description text in the database.

## 2. First collection (US1, SC-001)

```bash
uv run python -m jobfinder.ashby https://jobs.ashbyhq.com/ashby --db /tmp/jf.db
```

Expected: `ashby: found=N added=N ...`. Check the count:

```bash
sqlite3 /tmp/jf.db "select count(*) from jobs where board_slug='ashby' and closed_at is null"
```

It should equal N, and equal the number of jobs shown at https://jobs.ashbyhq.com/ashby.

## 3. Re-run (US2, SC-003)

Run the same command again. Expected: `added=0 closed=0`, and the row count is unchanged.

## 4. Closing and reopening (US2 scenarios 3–4)

```bash
sqlite3 /tmp/jf.db "insert into jobs (board_slug, ashby_id, title, job_url, first_seen_at, last_seen_at)
  values ('ashby','fake-id','Gone job','https://x','2026-01-01','2026-01-01')"
uv run python -m jobfinder.ashby https://jobs.ashbyhq.com/ashby --db /tmp/jf.db
```

Expected: `closed=1`, and `fake-id` now has a `closed_at` value.

## 5. Failures leave data untouched (US3, SC-005)

```bash
uv run python -m jobfinder.ashby https://example.com/careers --db /tmp/jf.db      # not Ashby
uv run python -m jobfinder.ashby https://jobs.ashbyhq.com/no-such-co-zzz --db /tmp/jf.db  # 404
```

Expected: an `ERROR` line on stderr for each, exit code 1, and no change in the `jobs` table.

## 6. No descriptions stored (FR-004)

```bash
sqlite3 /tmp/jf.db ".schema jobs"
```

Expected: there is no description column.

## 7. Performance (SC-004)

Time step 2 with `time`. Expected: under 60 s (in practice it's a single request).
