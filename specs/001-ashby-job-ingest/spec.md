# Feature Specification: Ashby Job Ingest

**Feature Branch**: `001-ashby-job-ingest`

**Created**: 2026-12-03

**Status**: Draft

**Input**: User description: "Build a component that given a URL, reads the jobs on an Ashby ATS and stores them in a database. Check out the README.md for understand where it fits in the bigger picture."

## Context

jobfinder collects startup job postings for personal review. The pipeline is: find companies (from VC portfolio pages) → record company details → collect each company's open jobs → filter and browse them in a frontend. Many startups host their careers page on an applicant tracking system (ATS) such as Ashby. This feature covers step 3 for companies that use Ashby: given the address of a company's Ashby job board, collect its open jobs and save them so later steps (filtering, the frontend) can use them.

## Clarifications

### Session 2026-12-03

- Q: If full job descriptions aren't stored, what should be kept about a job's content beyond its title, team, location, employment type and pay? → A: Store nothing from the description. Keep the listing details (title, team, location, workplace type, employment type, pay range) plus the posting link.

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Collect all open jobs from one Ashby board (Priority: P1)

The operator (the person running jobfinder) has the address of a company's Ashby job board. They run the component with that address. It collects every job currently listed on the board and saves each one, with the details needed for later filtering (title, team/department, location, remote status, employment type, pay range, link to the posting, date posted). The job description itself is not stored; the posting link leads to it.

**Why this priority**: This is the whole point of the feature. Without it, no Ashby jobs reach the database.

**Independent Test**: Run the component against a real public Ashby board, then check that the number of saved jobs matches the number shown on the board and that a sample of saved jobs matches what is on their posting pages.

**Acceptance Scenarios**:

1. **Given** a valid Ashby job board address with N open jobs and an empty database, **When** the operator runs the component, **Then** N jobs are saved, each linked to that board, and the operator sees a summary saying N jobs were added.
2. **Given** a saved job, **When** the operator looks it up, **Then** it has the title, location(s), remote status, team/department, employment type, pay range, posting link and date posted as shown on the board (fields the board leaves out are left empty, not made up).
3. **Given** a board with zero open jobs, **When** the operator runs the component, **Then** nothing is saved, the run counts as a success, and the summary reports 0 jobs.

---

### User Story 2 - Re-run without duplicates and keep the data current (Priority: P2)

The operator runs the component again on the same board days later. Jobs already saved are updated rather than duplicated, new jobs are added, and jobs no longer on the board are marked as closed (not deleted), so the operator can tell what is still open.

**Why this priority**: Job boards change all the time. Without this, repeated runs fill the database with duplicates and stale postings, and the frontend can't show only open jobs.

**Independent Test**: Run twice against the same board and check the job count does not grow. Then simulate the board losing one job and gaining another, and check that one job is marked closed, one is added and the rest are unchanged.

**Acceptance Scenarios**:

1. **Given** a board already collected and unchanged since then, **When** the operator runs the component again, **Then** no new job records appear and the summary reports 0 added, 0 closed and N unchanged or updated.
2. **Given** a saved job whose title or location has since changed on the board, **When** the component runs, **Then** the saved job shows the new details and keeps its identity, including when it was first seen.
3. **Given** a saved open job that is no longer on the board, **When** the component runs, **Then** that job is marked closed with the date it was found missing, and its data is kept.
4. **Given** a job previously marked closed that appears on the board again, **When** the component runs, **Then** it is marked open again.

---

### User Story 3 - Clear feedback when the board can't be read (Priority: P3)

The operator gives an address that is not an Ashby board, has a typo, or points to a board that no longer exists, or the site is unreachable. The component stops cleanly, explains what went wrong, and leaves the existing data untouched.

**Why this priority**: The component will be run against many companies, often without anyone watching. Failures must be clear and must never damage data that is already saved.

**Independent Test**: Run with a non-Ashby address, a non-existent Ashby board, and while the network is unavailable. Each run should give a distinct, understandable error and leave the database unchanged.

**Acceptance Scenarios**:

1. **Given** an address that is not an Ashby job board, **When** the operator runs the component, **Then** it reports that the address is not a recognized Ashby board and saves nothing.
2. **Given** an Ashby address for a company board that does not exist, **When** the operator runs the component, **Then** it reports that the board was not found and saves nothing.
3. **Given** previously saved jobs for a board and a temporary network failure, **When** the component runs, **Then** it reports the failure and does **not** mark any saved jobs as closed.

---

### Edge Cases

- Address variations: with or without trailing slash, `http` vs `https`, extra query parameters, or the address of a single job posting on the board. The component should identify the same company board in each case.
- A job listed in several locations is saved once, with all its locations, not once per location.
- Very large boards (hundreds of jobs) are collected in full.
- The board provides a full description for each job: it is ignored and none of its text is saved, not even an excerpt.
- Jobs the board marks as unlisted or hidden are not collected.
- Two runs on the same board at the same time must not create duplicate jobs.
- If the board's data comes back in an unexpected shape (for example after the ATS changes its format), the run fails with a clear message instead of saving partial or garbled jobs.

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: The component MUST accept the address of an Ashby job board (or of a job posting on that board) as its input.
- **FR-002**: The component MUST identify the company board from the address and reject addresses that do not belong to Ashby, with a clear message.
- **FR-003**: The component MUST collect every publicly listed job on the board in a single run.
- **FR-004**: For each job, the component MUST save, where the board provides them: the board's own job identifier, title, team/department, location(s), remote/hybrid/on-site status, employment type, compensation summary, posting link, application link and date published. It MUST NOT save any job description text (full or partial).
- **FR-005**: Each saved job MUST be linked to the board it came from (the company's board identifier and the address used).
- **FR-006**: The component MUST treat the board's job identifier as the job's identity, so re-runs update existing jobs instead of creating duplicates.
- **FR-007**: The component MUST record when each job was first seen and last seen, and whether it is currently open.
- **FR-008**: After a fully successful collection, the component MUST mark as closed any previously open job from that board that is no longer listed. It MUST NOT do this after a failed or partial collection.
- **FR-009**: A run MUST either save all its changes for a board or none of them (no half-applied runs).
- **FR-010**: At the end of every run, the component MUST report a summary: board, jobs found, added, updated, closed and reopened, or the reason for failure.
- **FR-011**: The component MUST be usable on its own (operator gives one address) and callable by the wider jobfinder pipeline (company list → careers page → this component) without manual steps.
- **FR-012**: The component MUST only read publicly available job information, identify itself honestly when it makes requests, and limit how often it makes them so it doesn't overload the job board.
- **FR-013**: The saved job data MUST follow a documented, versioned format so the frontend and other components can depend on it.

### Key Entities

- **Job Board**: A company's job board on Ashby. Attributes: board identifier (company slug), board address, ATS name ("Ashby"), when last collected successfully, result of the last collection. Can later be linked to a Company record from earlier pipeline steps.
- **Job**: One job posting on a board. Attributes: ATS job identifier, title, team/department, locations, workplace type (remote/hybrid/on-site), employment type, compensation summary, posting link, application link, date published, first seen, last seen, open/closed status, date closed. Belongs to exactly one Job Board.
- **Run Summary** (reported, not stored): the result of one run against one board, given at the end of the run. On success: board, counts of jobs found, added, updated, unchanged, closed and reopened. On failure: board and the reason for failure. The board's last attempt time, last success time and last error are kept on the Job Board.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: On a sample of at least 5 real public Ashby boards, the number of saved open jobs matches the number shown on each board 100% of the time.
- **SC-002**: For a random sample of 20 saved jobs, title, location and posting link match the live posting in 100% of cases.
- **SC-003**: Running the component twice in a row on an unchanged board produces zero new job records.
- **SC-004**: A board with up to 500 jobs is fully collected and saved in under 1 minute on a typical home internet connection.
- **SC-005**: In tests with invalid addresses, missing boards and network failures, 100% of runs end with a clear error message and leave saved data unchanged.
- **SC-006**: A reviewer can read and understand the whole component in a single sitting (in line with the project's reviewability principle).

## Assumptions

- The operator is the single user. The data is for personal use and will not be published or redistributed (per README).
- Ashby job boards publish their job listings openly, and reading them is allowed. Only that public listing information is used. No logins, and no bypassing access restrictions.
- Job descriptions are not stored, to avoid copying copyrighted content (per README). Filtering by interest relies on title, team and location for now; extracting tags from descriptions could be a later, separate feature.
- Finding a company's Ashby board address (from its website or careers page) is a separate, earlier step and is out of scope. This component starts from a board address.
- Linking boards to Company records from earlier pipeline steps is out of scope for now. The board identifier is stored so the link can be made later.
- Scheduling (when and how often to run) and the frontend are out of scope. Running on demand is enough for this feature.
- Closed jobs are kept indefinitely. Cleaning up old records is out of scope.
- Other ATS providers (e.g. Greenhouse) will be separate components that save into the same job format. This feature only covers Ashby and does not build a shared multi-ATS framework (per the "optimize for deletion" principle).
