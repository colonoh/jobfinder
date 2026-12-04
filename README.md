# jobfinder

A website for collecting and reviewing (startup) job postings.

1. Parses VC websites (+ycombinator) for a list of companies
	- E.g. a16z, Sequoia Capital, Lightspeed Venture Partners, Accel, Index Ventures
2. For each company's website, stores info about what the startup does and where it is located
3. If it has a careers section, stores info about each job.  Many startup websites use an ATS
	- E.g. Asbhy, Greenhouse
4. Data on companies and jobs is available on a frontend so the companies and jobs can be filtered based on industry, location, and interest

## Notes
- Stay legal (only access publicly available information, respect applicable website restrictions, and don't republish copyrighted content)
- No intention on hosting or publishing the data (for personal use only)
- Free or very low costs


## Development notes
- An experiment in AI-directed software development
- Use Python and pre-existing libraries when possible - aim for understandable and concise code (for reviewability)
- Runs on Linux via Docker
- Stretch goal: hosted on AWS
- Stretch goal: task's executed on AWS lambda with some sort of control panel to manage them
## Running the Ashby ingester

Collects the open jobs from one or more Ashby job boards into a local SQLite database (`data/jobfinder.db` by default; override with `--db` or `JOBFINDER_DB`). Job descriptions are not stored.

```bash
uv sync
uv run python -m jobfinder.ashby https://jobs.ashbyhq.com/ashby https://jobs.ashbyhq.com/linear

# or with Docker
docker build -t jobfinder .
docker run --rm -v "$PWD/data:/app/data" jobfinder https://jobs.ashbyhq.com/ashby
```

Tests: `uv run pytest` (offline) and `uv run pytest -m live` (5 real boards). Full validation steps are in [specs/001-ashby-job-ingest/quickstart.md](specs/001-ashby-job-ingest/quickstart.md).
