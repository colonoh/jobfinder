# Research: Lever Job Ingest

Findings about the Lever API come from live requests made on 2026-12-06. Anything not covered here is the same as in [spec 001 research](../001-ashby-job-ingest/research.md) and [spec 003 research](../003-greenhouse-job-ingest/research.md).

## 1. How to read a Lever job board

- **Decision**: Use Lever's public Postings API: `GET https://api.lever.co/v0/postings/{slug}?mode=json`. Make **one request per board, without paging**.
- **Rationale**: Lever documents this API for building custom careers pages, so the data is explicitly public. `api.lever.co/robots.txt` says `Allow: /` and `Crawl-delay: 1`, which the existing 1 s delay between boards already respects. Observed behaviour:
  - **Response:** a bare JSON **list** of postings. Palantir returned 302 jobs (about 5.9 MB) in one response. An empty board (e.g. `whoop`) returns `[]`.
  - **Unknown board:** HTTP **404** with `{"ok": false, "error": "Document not found"}`.
  - **Slugs are case-sensitive:** `spotify` returns 200 but `SPOTIFY` returns 404. Unlike Ashby and Greenhouse, the slug is **kept as given, not lowercased**.
  - **Fields:** `id` (UUID), `text` (title), `categories.{team, department, location, commitment, allLocations}`, `workplaceType` (`onsite` / `remote` / `hybrid` / `unspecified`), `hostedUrl`, `applyUrl`, `createdAt` (epoch milliseconds) and `country`. Some boards also send `salaryRange.{min, max, currency, interval}` and `salaryDescription`.
  - **Long text:** `description`, `descriptionPlain`, `descriptionBody*`, `opening*`, `lists`, `additional*` and `salaryDescription*` are all long-form text.
- **Paging**: the API supports `limit` and `skip`, but returns everything when you leave them out. Checked on Palantir: `skip=300` returns the last 2 of the same 302 jobs. Single request was chosen as the simplest option. Revisit if a live board ever shows fewer saved jobs than its page lists (the SC-001 live test would catch that).
- **Alternatives considered**: always paging with `limit=100`, which means more requests and a loop for no observed benefit. Scraping `jobs.lever.co` pages, which is fragile; that site's robots.txt also sets `ai-train=no, use=reference`. We never fetch `jobs.lever.co`; we only parse its URLs.

## 2. Accepted board addresses (FR-001)

- **Decision**: Accept `http(s)://jobs.lever.co/{slug}[/{posting-id}[/apply]]`, with any query string (e.g. `?lever-source=…`) and an optional trailing slash. The slug is the first path segment, **with its case kept**. Any other host, including `jobs.eu.lever.co` (EU region; spec Assumptions), is rejected with "not a recognized Lever job board URL". The standard board URL is `https://jobs.lever.co/{slug}`.

## 3. Mapping Lever postings into the shared job format (schema v2, unchanged)

| Shared column | Lever source |
|---|---|
| `ats_job_id` | `id` |
| `title` | `text` |
| `team` | `categories.team` |
| `department` | `categories.department` |
| `locations` | De-duplicated `[categories.location] + categories.allLocations`, order kept. 72 of 659 sampled jobs have more than one |
| `workplace_type` | `onsite`→`OnSite`, `remote`→`Remote`, `hybrid`→`Hybrid`, `unspecified` or missing → NULL |
| `employment_type` | `categories.commitment`, stored as is (e.g. `Full-time`, `Permanent`, `Internship`) |
| `compensation` | Built from `salaryRange`: `"{currency} {min:,} – {max:,} ({interval})"`, e.g. `USD 75,645 – 94,556 (per-year-salary)`. NULL unless currency, min and max are all present; the interval part is left out when it's missing |
| `job_url` / `apply_url` | `hostedUrl` / `applyUrl` |
| `published_at` | `createdAt` (ms) → ISO-8601 UTC |
| `is_remote`, `updated_at` | NULL (not provided; `is_remote` isn't derived, to avoid making data up) |

- **Workplace type is normalised; employment type isn't.** `workplace_type` is a closed set of three values on both ATSs, so mapping Lever onto Ashby's spelling makes filtering consistent across ATSs (FR-006). `employment_type` is free text on Lever (`Permanent`, `Internship/Co-op`, …), and mapping it onto Ashby's set would mean guessing. It's stored as given, and data-model.md says so.
- **Compensation**: only the structured `salaryRange` is used. `salaryDescription` is long-form text and is dropped like the description (spec FR-004 and Edge Cases).
- **No schema change**: every Lever field fits an existing v2 column, so FR-015 is met without a version bump.

## 4. Extracting shared ATS code (constitution principle 3, third occurrence)

- **Decision**: Add `src/jobfinder/ats.py` with the code that is now repeated across three modules:
  - the exception hierarchy `AtsError` → `InvalidBoardUrl`, `BoardNotFound`, `FetchFailed`, `UnexpectedFormat`
  - `fetch_json(url, params, session, source)`: HTTP with the User-Agent and timeout, mapping 404, other errors, connection failures and non-JSON bodies to the exceptions
  - `validate(type_, data)`: a pydantic `TypeAdapter` wrapper that turns `ValidationError` into `UnexpectedFormat("unexpected response format: <loc>: <msg>")`
  - `ingest(conn, ats, slug, board_url, now, collect)`: runs `collect()` to get rows, records the failure on `AtsError`, and calls `db.apply_board`
  - `run_cli(argv, prog, source, parse_board_url, ingest_board)`: the shared `main()` loop

  Each ATS module keeps only what is specific to it: URL parsing, pydantic models, request parameters, `to_job_row`, and thin `ingest_board` and `main` wrappers.
- **Rationale**:
  - The constitution says "Duplication below three occurrences is cheaper than the wrong abstraction". This is the third occurrence, and the duplicated code is already proven identical. `main()` in `ashby.py` and `greenhouse.py` differ only in names, and `fetch_board` differs by one parameter.
  - Extracting functions keeps each ATS module readable from top to bottom and deletable on its own. The modules call `ats` helpers rather than plugging into a framework.
- **Backwards compatibility (FR-015)**: `jobfinder.ashby` and `jobfinder.greenhouse` keep their public names. `AshbyError`, `GreenhouseError`, `InvalidBoardUrl` and the other exception names stay importable as aliases of the shared classes. Error messages are byte-for-byte unchanged: the source label ("Ashby", "Greenhouse", "Lever") is passed in. The existing test suites must pass with no changes beyond imports (SC-006).
- **Alternatives considered**:
  - An `AtsAdapter` base class or a registry of ATSs. That's the framework the specs explicitly rule out, and it makes the control flow harder to follow.
  - Leaving the duplication in place. That would ignore the constitution's threshold, and a fourth ATS would make it worse.

## 5. Live test boards (SC-001, SC-002)

- **Decision**: `palantir` (302 jobs), `zoox` (247), `spotify` (110), `matchgroup` (74) and `ro` (56), all confirmed live on 2026-12-06. The same SC-002 sample check as Greenhouse: 4 random jobs per board, 20 in total.
