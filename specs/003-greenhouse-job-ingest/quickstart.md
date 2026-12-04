# Quickstart: Greenhouse Job Ingest

How to check that the feature works end to end. The interface is described in [contracts/cli.md](contracts/cli.md) and the tables in [data-model.md](data-model.md).

## Prerequisites

`uv` and, for the live checks, internet access to `boards-api.greenhouse.io` and `api.ashbyhq.com`. Run `uv sync` first.

## 1. Automated tests (offline)

```bash
uv run pytest            # Ashby + Greenhouse + schema v2, no network
uv run pytest -m live    # optional: 5 Ashby + 5 Greenhouse boards, incl. the 20-job SC-002 sample
```

Expected: all tests pass. That includes every spec 001 test (SC-006), plus tests for refusing v1 databases and for one slug on two ATSs (SC-007).

## 2. First collection (US1, SC-001)

```bash
uv run python -m jobfinder.greenhouse https://job-boards.greenhouse.io/discord --db /tmp/jf.db
```

Expected: `discord: found=N added=N ...`, where N equals the number of jobs listed at that URL.

## 3. Address forms (FR-001)

Run step 2 again with `https://boards.greenhouse.io/discord` and with `https://boards.greenhouse.io/embed/job_board?for=discord`.

Expected: `added=0` each time, because the same board was identified.

## 4. Mixed ATS database (US1 scenario 4, FR-006)

```bash
uv run python -m jobfinder.ashby https://jobs.ashbyhq.com/linear --db /tmp/jf.db
sqlite3 /tmp/jf.db "select b.ats, count(*) from jobs j join boards b on b.id=j.board_id where j.closed_at is null group by b.ats"
```

Expected: two rows, `ashby` and `greenhouse`, each with its count.

## 5. Old databases are refused (FR-015, SC-006)

Use a database created by the spec 001 code (for example, the `main` branch before this feature):

```bash
uv run python -m jobfinder.greenhouse https://job-boards.greenhouse.io/discord --db /tmp/v1.db
```

Expected: it fails with `database is schema v1; delete it and re-run collection to rebuild at v2`, and the file is left unchanged. Delete it, re-run, and it works.

## 6. Failures (US3, SC-005)

```bash
uv run python -m jobfinder.greenhouse https://jobs.ashbyhq.com/linear --db /tmp/jf.db            # not Greenhouse
uv run python -m jobfinder.greenhouse https://job-boards.greenhouse.io/no-such-co-zzz --db /tmp/jf.db  # 404
```

Expected: an `ERROR` line for each, exit code 1, and no change to `jobs` or `boards`.

## 7. Re-run and size (US2, SC-003, SC-004)

```bash
time uv run python -m jobfinder.greenhouse https://job-boards.greenhouse.io/stripe --db /tmp/jf.db   # twice
```

Expected: the second run reports `added=0 closed=0`, and each run takes under 60 s.
