# Quickstart: Lever Job Ingest

How to check that the feature works end to end. The interface is described in [contracts/cli.md](contracts/cli.md) and the Lever mapping in [data-model.md](data-model.md).

## Prerequisites

`uv` and, for the live checks, internet access to `api.lever.co` (plus the Ashby and Greenhouse APIs for their live tests). Run `uv sync` first.

## 1. Automated tests

```bash
uv run pytest            # offline: Ashby + Greenhouse (unchanged) + Lever + shared ats helpers
uv run pytest -m live    # 5 boards per ATS (15 total), incl. 20-job SC-002 samples for Greenhouse and Lever
```

Expected: all tests pass. The existing Ashby and Greenhouse tests should need no changes beyond imports (SC-006).

## 2. First collection (US1, SC-001)

```bash
uv run python -m jobfinder.lever https://jobs.lever.co/ro --db /tmp/jf.db
```

Expected: `ro: found=N added=N ...`, where N equals the number of jobs listed at https://jobs.lever.co/ro.

## 3. Address forms (FR-001)

Re-run step 2 with a job URL (`https://jobs.lever.co/ro/<posting-id>`) and its `/apply` URL, both taken from the board page.

Expected: `added=0` each time, because the same board was identified.

## 4. All three ATSs together (US1 scenario 4)

```bash
uv run python -m jobfinder.ashby https://jobs.ashbyhq.com/linear --db /tmp/jf.db
uv run python -m jobfinder.greenhouse https://job-boards.greenhouse.io/discord --db /tmp/jf.db
sqlite3 /tmp/jf.db "select b.ats, count(*), count(j.workplace_type) from jobs j join boards b on b.id=j.board_id group by b.ats"
```

Expected: three rows (`ashby`, `greenhouse`, `lever`). Lever and Ashby rows have `workplace_type` set, using the same `OnSite`/`Remote`/`Hybrid` values.

## 5. Failures (US3, SC-005)

```bash
uv run python -m jobfinder.lever https://job-boards.greenhouse.io/discord --db /tmp/jf.db   # not Lever
uv run python -m jobfinder.lever https://jobs.lever.co/no-such-co-zzz --db /tmp/jf.db        # 404
uv run python -m jobfinder.lever https://jobs.lever.co/RO --db /tmp/jf.db                    # case matters: 404
```

Expected: an `ERROR` line for each, exit code 1, and no change to `jobs` or `boards`.

## 6. Re-run and size (US2, SC-003, SC-004)

```bash
time uv run python -m jobfinder.lever https://jobs.lever.co/palantir --db /tmp/jf.db   # twice
```

Expected: the second run reports `added=0 closed=0`, and each run takes under 60 s.
