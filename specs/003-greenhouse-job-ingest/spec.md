# Feature Specification: Greenhouse Job Ingest

**Feature Branch**: `003-greenhouse-job-ingest`

**Created**: 2026-12-04

**Status**: Draft

**Input**: User description: "Create another component which handles Greenhouse ATS boards."

## Context

jobfinder collects startup job postings for personal review. The pipeline is: find companies (from VC portfolio pages) → record company details → collect each company's open jobs → filter and browse them in a frontend. Step 3 already works for companies whose careers page is hosted on Ashby (spec [001-ashby-job-ingest](../001-ashby-job-ingest/spec.md)). Greenhouse is the other common applicant tracking system (ATS) among startups. This feature does the same job for Greenhouse: given the address of a company's Greenhouse job board, collect its open jobs and save them alongside the Ashby jobs, so later steps can treat jobs from both sources the same way.

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Collect all open jobs from one Greenhouse board (Priority: P1)

The operator (the person running jobfinder) has the address of a company's Greenhouse job board. They run the component with that address. It collects every job currently listed on the board and saves each one, with the listing details needed for later filtering: title, department, location(s) (including office locations), link to the posting, and when it was first published or last updated. Job descriptions are not stored (same rule as for Ashby).

**Why this priority**: This is the whole point of the feature. Without it, no Greenhouse jobs reach the database.

**Independent Test**: Run the component against a real public Greenhouse board, then check that the number of saved jobs matches the number shown on the board and that a sample of saved jobs matches what is on their posting pages.

**Acceptance Scenarios**:

1. **Given** a valid Greenhouse job board address with N open jobs and no saved jobs for that board, **When** the operator runs the component, **Then** N jobs are saved, each linked to that board, and the operator sees a summary saying N jobs were added.
2. **Given** a saved job, **When** the operator looks it up, **Then** it has the title, department(s), location(s) (including office locations), posting link and date published or updated as shown on the board. Fields the board leaves out are left empty, not made up.
3. **Given** a board with zero open jobs, **When** the operator runs the component, **Then** nothing is saved, the run counts as a success, and the summary reports 0 jobs.
4. **Given** jobs already saved from Ashby boards, **When** Greenhouse jobs are saved, **Then** both sets can be listed and filtered together in the same way (by title, location, department and open status), and the source ATS of each job is visible.

---

### User Story 2 - Re-run without duplicates and keep the data current (Priority: P2)

The operator runs the component again on the same board later. Jobs already saved are updated rather than duplicated, new jobs are added, jobs no longer on the board are marked closed (not deleted), and jobs that reappear are marked open again. This is the same lifecycle as Ashby jobs.

**Why this priority**: Job boards change all the time. Without this, repeated runs create duplicates and stale postings.

**Independent Test**: Run twice against the same board and check the job count does not grow. Then simulate the board losing one job and gaining another, and check that one job is marked closed, one is added and the rest are unchanged.

**Acceptance Scenarios**:

1. **Given** a board already collected and unchanged since then, **When** the operator runs the component again, **Then** no new job records appear and the summary reports 0 added and 0 closed.
2. **Given** a saved job whose title or location has since changed on the board, **When** the component runs, **Then** the saved job shows the new details and keeps its identity, including when it was first seen.
3. **Given** a saved open job that is no longer on the board, **When** the component runs, **Then** that job is marked closed with the date it was found missing, and its data is kept.
4. **Given** a job previously marked closed that appears on the board again, **When** the component runs, **Then** it is marked open again.

---

### User Story 3 - Clear feedback when the board can't be read (Priority: P3)

The operator gives an address that is not a Greenhouse board, has a typo, or points to a board that no longer exists, or the site is unreachable. The component stops cleanly, explains what went wrong, and leaves the existing data untouched.

**Why this priority**: The component will be run against many companies, often without anyone watching. Failures must be clear and must never damage saved data.

**Independent Test**: Run with a non-Greenhouse address, a non-existent Greenhouse board, and while the network is unavailable. Each run should give a distinct, understandable error and leave the database unchanged.

**Acceptance Scenarios**:

1. **Given** an address that is not a Greenhouse job board (including an Ashby address), **When** the operator runs the component, **Then** it reports that the address is not a recognized Greenhouse board and saves nothing.
2. **Given** a Greenhouse address for a company board that does not exist, **When** the operator runs the component, **Then** it reports that the board was not found and saves nothing.
3. **Given** previously saved jobs for a board and a temporary network failure, **When** the component runs, **Then** it reports the failure and does **not** mark any saved jobs as closed.

---

### Edge Cases

- **Address variations**: Greenhouse boards appear under more than one address form: the classic board address, the newer board address, an embedded-board address that names the company in a query parameter, and the address of a single job posting. With or without a trailing slash, `http` or `https`, and with extra query parameters, the component should identify the same company board in each case.
- **Same identifier on both ATSs**: a company may use the same board identifier on Greenhouse as another company uses on Ashby (e.g. "acme" on both). These are different boards. Their jobs must not overwrite, close or reopen each other.
- **Several locations or offices**: a job in several locations or offices is saved once, with all of them in its locations list (duplicates removed), not once per location.
- **Large boards**: very large boards (hundreds of jobs) are collected in full.
- **Descriptions**: the board provides a full description for each job. It is ignored and none of its text is saved, not even an excerpt.
- **Unexpected data**: if the board's data comes back in an unexpected shape, the run fails with a clear message instead of saving partial or garbled jobs.
- **Two runs at once**: two runs on the same board at the same time must not create duplicate jobs.

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: The component MUST accept the address of a Greenhouse job board, in any of the address forms listed under Edge Cases, or the address of a job posting on that board.
- **FR-002**: The component MUST identify the company board from the address and reject addresses that do not belong to Greenhouse, with a clear message.
- **FR-003**: The component MUST collect every publicly listed job on the board in a single run.
- **FR-004**: For each job, the component MUST save, where the board provides them: the board's own job identifier, title, department(s), location(s), posting link, and date published or last updated. Office locations are saved as part of the job's locations, not as a separate field. It MUST NOT save any job description text (full or partial).
- **FR-005**: Each saved job MUST be linked to the board it came from (ATS name, the company's board identifier and the address used).
- **FR-006**: Jobs MUST be saved in the same shared job format as Ashby jobs, so the frontend and other consumers can list, filter and track the open status of jobs from both ATSs without treating them differently. Fields that only one ATS provides are left empty for the other.
- **FR-007**: A board's identity MUST include its ATS, so boards and jobs from different ATSs never collide, even when their identifiers are the same.
- **FR-008**: The component MUST treat the board's job identifier, within that board, as the job's identity, so re-runs update existing jobs instead of creating duplicates.
- **FR-009**: The component MUST record when each job was first seen and last seen, and whether it is currently open.
- **FR-010**: After a fully successful collection, the component MUST mark as closed any previously open job from that board that is no longer listed. It MUST NOT do this after a failed or partial collection, and MUST NOT affect jobs from any other board.
- **FR-011**: A run MUST either save all its changes for a board or none of them.
- **FR-012**: At the end of every run, the component MUST report a summary: board, jobs found, added, updated, unchanged, closed and reopened, or the reason for failure. This is the same summary format as the Ashby component.
- **FR-013**: The component MUST be usable on its own (operator gives one or more addresses) and callable by the wider jobfinder pipeline without manual steps.
- **FR-014**: The component MUST only read publicly available job information, identify itself honestly when it makes requests, and limit how often it makes them so it doesn't overload the job board.
- **FR-015**: Existing Ashby behaviour MUST keep working after this feature. The one intended exception is how the packaged (container) version is started: it changes so every ATS component is started the same way, by naming the component. Consistency going forward is preferred over compatibility with the previous start command. If the shared saved-data format has to change to support Greenhouse, the change MUST come with a new format version. A database saved in an older format MUST be refused with a clear message telling the operator to rebuild it; it must never be misread. Upgrading old databases in place isn't required (see Assumptions).

### Key Entities

- **Job Board**: A company's job board on an ATS. Attributes: ATS name (Ashby or Greenhouse), board identifier, board address, when last collected successfully, last error. It is identified by the ATS together with the board identifier. This entity is shared with spec 001.
- **Job**: One job posting on a board, in the shared job format (spec 001). For Greenhouse, it's filled from: ATS job identifier, title, department(s), location(s) (the job's location plus its office locations), posting link, date published or updated, first seen, last seen, and open/closed status. Fields Greenhouse doesn't provide are left empty: workplace type, employment type, compensation and application link. Each job belongs to exactly one Job Board.
- **Run Summary** (reported, not stored): the result of one run against one board. Same as spec 001.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: On a sample of at least 5 real public Greenhouse boards, the number of saved open jobs matches the number shown on each board 100% of the time.
- **SC-002**: For a random sample of 20 saved Greenhouse jobs, title, location and posting link match the live posting in 100% of cases.
- **SC-003**: Running the component twice in a row on an unchanged board produces zero new job records.
- **SC-004**: A board with up to 500 jobs is fully collected and saved in under 1 minute on a typical home internet connection.
- **SC-005**: In tests with invalid addresses, missing boards and network failures, 100% of runs end with a clear error message and leave saved data unchanged.
- **SC-006**: After this feature ships, every existing Ashby check from spec 001 still passes, and opening a database in the old format is refused with a clear message 100% of the time.
- **SC-007**: When the same board identifier is used on both ATSs, collecting one never changes the other's jobs. This is verified by test.
- **SC-008**: A reviewer can read and understand the Greenhouse component in a single sitting.

## Assumptions

- The operator is the single user. The data is for personal use and will not be published (per README).
- Greenhouse job boards publish their job listings openly, and reading them is allowed. Only that public listing information is used. No logins, no private or partner access, and no bypassing access restrictions.
- Job descriptions are not stored (same decision as spec 001, clarified 2026-12-03). Greenhouse usually puts pay ranges inside the description, so compensation is left empty for Greenhouse jobs rather than extracted from it.
- Finding a company's Greenhouse board address is a separate, earlier step and is out of scope.
- Company-branded careers pages on a company's own domain are out of scope. Only addresses on Greenhouse's own board domains are accepted.
- Scheduling, the frontend and linking boards to Company records are out of scope, as in spec 001.
- This is a separate component from the Ashby one, sharing only the saved-data format. It doesn't add a general multi-ATS framework (constitution: "optimize for deletion"). Small amounts of duplication with the Ashby component are acceptable.
- Closed jobs are kept indefinitely.
- No production database existed when this feature was planned (2026-12-04): only throwaway test databases. So databases in the old format are rebuilt by collecting again, not upgraded. The only loss is history (first-seen dates and closed jobs) in throwaway data. Once a database worth keeping exists, future format changes will need a real upgrade path.
