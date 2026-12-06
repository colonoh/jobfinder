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
## Collecting jobs (Ashby, Greenhouse and Lever)

Collects the open jobs from Ashby, Greenhouse and Lever job boards into one local SQLite database (`data/jobfinder.db` by default; override with `--db` or `JOBFINDER_DB`). All components share the same storage format (schema v2). A database from an older schema (v1) is refused: delete it and collect again. Job descriptions are not stored.

```bash
uv sync
uv run python -m jobfinder.ashby https://jobs.ashbyhq.com/ashby https://jobs.ashbyhq.com/linear
uv run python -m jobfinder.greenhouse https://job-boards.greenhouse.io/discord
uv run python -m jobfinder.lever https://jobs.lever.co/ro   # Lever board names are case-sensitive

# or with Docker: name the component to run
docker build -t jobfinder .
docker run --rm -v "$PWD/data:/app/data" jobfinder jobfinder.ashby https://jobs.ashbyhq.com/ashby
docker run --rm -v "$PWD/data:/app/data" jobfinder jobfinder.greenhouse https://job-boards.greenhouse.io/discord
docker run --rm -v "$PWD/data:/app/data" jobfinder jobfinder.lever https://jobs.lever.co/ro
```

Tests: `uv run pytest` (offline) and `uv run pytest -m live` (5 real boards per ATS). Validation steps: [Ashby quickstart](specs/001-ashby-job-ingest/quickstart.md), [Greenhouse quickstart](specs/003-greenhouse-job-ingest/quickstart.md), [Lever quickstart](specs/004-lever-job-ingest/quickstart.md).
