# Core principles (v1)

### 1. Specification-Driven Development

Every feature MUST begin as a written specification in specs/ before any 
implementation begins. The sequence MUST be: specify → clarify (where 
ambiguity exists) → plan → tasks → implement. Code that has no traceable spec or task MUST NOT be merged.

Rationale: This project is an experiment in AI-directed development. 
Specifications are the durable source of intent, and they keep generated 
code reviewable against stated requirements.

### 2. Aim for human reviewability

When reasonable, use pre-existing libraries instead of implementing something 
from scratch.  Sastisfy requirements while minimizing the number of moving 
parts and lines of code.

### 3. Optimize for deletion, not extension

A module must be small enough that one engineer can delete and rewrite it in a
day. Reject speculative abstractions. Inline until it hurts, then extract.
Duplication below three occurrences is cheaper than the wrong abstraction.

### 4. Make dependencies explicit

No hidden coupling, no implicit global state, no import-time side effects.
A reader must be able to see every dependency of a function in its signature
or at the top of its file. Dependency injection over singletons.

### 5. Contract at the boundary, not in the middle

Every producer/consumer boundary (HTTP, queue, file, database) must have a
schema with a version. Semantic reconciliation happens at the boundary, owned
by the side that understands both contexts. No shared mutable schemas.

### 6. Test the transformation, not the plumbing

Unit tests cover pure transformation logic. Integration tests cover the
boundaries. Do not mock what you own; do mock what you do not. A green CI
without a failing test for the bug you just fixed is not green.
