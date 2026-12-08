# Feature Specification: Lever Job Ingest

**Feature Branch**: `004-lever-job-ingest`

**Created**: 2026-12-04

**Status**: Draft

**Input**: User description: "Add a component for Lever ATS"

## Context

jobfinder collects startup job postings for personal review. The pipeline is: find companies → record company details → collect each company's open jobs → filter and browse them in a frontend. Step 3 already works for two applicant tracking systems (ATSs):
- Ashby ([spec 001](../001-ashby-job-ingest/spec.md))
- Greenhouse ([spec 003](../003-greenhouse-job-ingest/spec.md)), which also introduced the shared job format that lets jobs from different ATSs sit side by side

Lever is the third common ATS among startups. This feature collects the open jobs on a company's Lever job board and saves them in that same shared format.

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Collect all open jobs from one Lever board (Priority: P1)

The operator (the person running jobfinder) has the address of a company's Lever job board. They run the component with that address. It collects every job currently listed on the board and saves each one with the listing details needed for later filtering:
- title
- team, department
- location(s)
- workplace type (on-site, remote, hybrid)
- employment type (e.g. full-time, contract)
- pay range, when the board publishes one as a separate field
- link to the posting, link to apply
- date the job was created

Job descriptions are not stored, the same rule as for Ashby and Greenhouse.

**Why this priority**: This is the whole point of the feature. Without it, no Lever jobs reach the database.

**Independent Test**: Run the component against a real public Lever board, then check that the number of saved jobs matches the number shown on the board and that a sample of saved jobs matches what is on their posting pages.

**Acceptance Scenarios**:

1. **Given** a valid Lever job board address with N open jobs and no saved jobs for that board, **When** the operator runs the component, **Then** N jobs are saved, each linked to that board, and the operator sees a summary saying N jobs were added.
2. **Given** a saved job, **When** the operator looks it up, **Then** it has the listing details above as shown on the board. Fields the board leaves out are left empty, not made up.
3. **Given** a board with zero open jobs, **When** the operator runs the component, **Then** nothing is saved, the run counts as a success, and the summary reports 0 jobs.
4. **Given** jobs already saved from Ashby and Greenhouse boards, **When** Lever jobs are saved, **Then** all three sets can be listed and filtered together in the same way, and the source ATS of each job is visible.

---

### User Story 2 - Re-run without duplicates and keep the data current (Priority: P2)

The operator runs the component again on the same board later. Jobs already saved are updated rather than duplicated, new jobs are added, jobs no longer on the board are marked closed (not deleted), and jobs that reappear are marked open again. This is the same lifecycle as the other ATSs.

**Why this priority**: Job boards change all the time. Without this, repeated runs create duplicates and stale postings.

**Independent Test**: Run twice against the same board and check the job count does not grow. Then simulate the board losing one job and gaining another, and check that one job is marked closed, one is added and the rest are unchanged.

**Acceptance Scenarios**:

1. **Given** a board already collected and unchanged since then, **When** the operator runs the component again, **Then** no new job records appear and the summary reports 0 added and 0 closed.
2. **Given** a saved job whose title or location has since changed on the board, **When** the component runs, **Then** the saved job shows the new details and keeps its identity, including when it was first seen.
3. **Given** a saved open job that is no longer on the board, **When** the component runs, **Then** that job is marked closed with the date it was found missing, and its data is kept.
4. **Given** a job previously marked closed that appears on the board again, **When** the component runs, **Then** it is marked open again.

---

### User Story 3 - Clear feedback when the board can't be read (Priority: P3)

The operator gives an address that is not a Lever board, has a typo, or points to a board that no longer exists, or the site is unreachable. The component stops cleanly, explains what went wrong, and leaves the existing data untouched.

**Why this priority**: The component will be run against many companies, often without anyone watching. Failures must be clear and must never damage saved data.

**Independent Test**: Run with a non-Lever address, a non-existent Lever board, and while the network is unavailable. Each run should give a distinct, understandable error and leave the database unchanged.

**Acceptance Scenarios**:

1. **Given** an address that is not a Lever job board (including an Ashby or Greenhouse address), **When** the operator runs the component, **Then** it reports that the address is not a recognized Lever board and saves nothing.
2. **Given** a Lever address for a company board that does not exist, **When** the operator runs the component, **Then** it reports that the board was not found and saves nothing.
3. **Given** previously saved jobs for a board and a temporary network failure, **When** the component runs, **Then** it reports the failure and does **not** mark any saved jobs as closed.

---

### Edge Cases

- **Address variations**: the board address, the address of a single job posting, and the application page for a job should all identify the same company board. This holds with or without a trailing slash, `http` or `https`, and extra query parameters.
- **Same identifier on another ATS**: a Lever board may share its identifier with an Ashby or Greenhouse board belonging to a different company. Their jobs must not overwrite, close or reopen each other.
- **Several locations**: a job listed in several locations is saved once, with all of them, de-duplicated.
- **Large boards**: very large boards (hundreds of jobs) are collected in full.
- **Descriptions**: the board provides a full description, requirements lists and other long text for each job. None of this text is saved, not even an excerpt.
- **Pay only in the description**: if pay appears only inside the description text, it is not extracted and the pay field stays empty.
- **Unexpected data**: if the board's data comes back in an unexpected shape, the run fails with a clear message instead of saving partial or garbled jobs.
- **Two runs at once**: two runs on the same board at the same time must not create duplicate jobs.

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: The component MUST accept the address of a Lever job board, or the address of a job posting or job application page on that board.
- **FR-002**: The component MUST identify the company board from the address and reject addresses that do not belong to Lever, with a clear message.
- **FR-003**: The component MUST collect every publicly listed job on the board in a single run.
- **FR-004**: For each job, the component MUST save, where the board provides them:
  - the board's own job identifier and the title
  - team, department and location(s)
  - workplace type and employment type
  - a pay range summary, only when the board provides it as a separate field
  - posting link, application link and date created

  It MUST NOT save any job description text (full or partial), including requirement lists and other long-form sections.
- **FR-005**: Each saved job MUST be linked to the board it came from: the ATS name, the board identifier and the board's standard address.
- **FR-006**: Jobs MUST be saved in the existing shared job format (spec 003), so the frontend can list, filter and track the open status of Lever jobs together with Ashby and Greenhouse jobs without treating them differently.
- **FR-007**: Board identity MUST include the ATS, so Lever boards never collide with boards on other ATSs that share an identifier.
- **FR-008**: The component MUST treat the board's job identifier, within that board, as the job's identity, so re-runs update existing jobs instead of creating duplicates.
- **FR-009**: The component MUST record when each job was first seen and last seen, and whether it is currently open.
- **FR-010**: After a fully successful collection, the component MUST mark as closed any previously open job from that board that is no longer listed. It MUST NOT do this after a failed or partial collection, and MUST NOT affect jobs from any other board.
- **FR-011**: A run MUST either save all its changes for a board or none of them.
- **FR-012**: At the end of every run, the component MUST report a summary: board, jobs found, added, updated, unchanged, closed and reopened, or the reason for failure. This is the same format as the other ATS components.
- **FR-013**: The component MUST be usable on its own (operator gives one or more addresses) and callable by the wider pipeline without manual steps. It MUST be started the same way as the other ATS components, by naming the component.
- **FR-014**: The component MUST only read publicly available job information, identify itself honestly, and limit how often it makes requests.
- **FR-015**: Existing Ashby and Greenhouse behaviour MUST keep working unchanged. The one allowed difference: each component's error types may become shared error types common to all ATS components. Errors are still raised with the same names and messages, but catching one component's base error type also catches the others'. Lever jobs SHOULD fit the current shared format without changing it. If a change is unavoidable, it MUST follow the versioning rule from spec 003: a new format version, with older databases refused with a clear rebuild message.

### Key Entities

- **Job Board**: shared with specs 001 and 003. For Lever, the ATS name is "lever", and the board identifier is the company's name in its Lever board address.
- **Job**: one posting, in the shared job format. For Lever, it's filled from:
  - ATS job identifier, title, team, department
  - location(s), workplace type, employment type
  - pay range summary (when provided as a separate field)
  - posting link, application link, date created
  - first seen, last seen, open/closed status

  Fields Lever doesn't provide are left empty. Each job belongs to exactly one Job Board.
- **Run Summary** (reported, not stored): same as specs 001 and 003.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: On a sample of at least 5 real public Lever boards, the number of saved open jobs matches the number shown on each board 100% of the time.
- **SC-002**: For a random sample of 20 saved Lever jobs, title, location and posting link match the live posting in 100% of cases.
- **SC-003**: Running the component twice in a row on an unchanged board produces zero new job records.
- **SC-004**: A board with up to 500 jobs is fully collected and saved in under 1 minute on a typical home internet connection.
- **SC-005**: In tests with invalid addresses, missing boards and network failures, 100% of runs end with a clear error message and leave saved data unchanged.
- **SC-006**: After this feature ships, every existing Ashby and Greenhouse check still passes.
- **SC-007**: When the same board identifier is used on Lever and another ATS, collecting one never changes the other's jobs. This is verified by test.
- **SC-008**: A reviewer can read and understand the Lever component in a single sitting.

## Assumptions

- The operator is the single user. The data is for personal use and will not be published (per README).
- Lever job boards publish their listings openly, and reading them is allowed. Only public listing information is used. No logins, no private access, and no bypassing access restrictions.
- Job descriptions are not stored (decision from 2026-12-03, applied to all ATSs). Pay is saved only when the board gives it as its own field, never extracted from description text.
- Finding a company's Lever board address is a separate, earlier step and is out of scope.
- Company-branded careers pages on a company's own domain, and Lever boards hosted in its EU region, are out of scope, consistent with the Greenhouse decision. Only addresses on Lever's main board domain are accepted.
- Scheduling, the frontend and linking boards to Company records are out of scope.
- This is a separate component that shares only the saved-data format and storage behaviour with the others. It doesn't add a general multi-ATS framework. This is now the third ATS component, which reaches the constitution's "three occurrences" threshold for duplication. Whether to extract the code the components share (such as the command-line loop and error types) is a planning decision for this feature, not a requirement.
- Closed jobs are kept indefinitely.
