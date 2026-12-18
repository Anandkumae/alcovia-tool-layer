# Alcovia Comprehensive Test Report

## Final Result

- Test command: `python -m pytest -v`
- Final result: **60 passed**
- Failures: **0**

## Coverage

- Authentication and authorization:
  - Parent, teen, and coach access relationships
  - Unrelated and unassigned access rejection
  - Unknown callers and malformed identities
  - Role spoofing
- Read tools:
  - Students, roadmaps, sessions, progress, and FAQ results
  - Missing records and empty progress
  - Session sorting and filtering
  - FAQ relevance and audience filtering
  - Internal session-note exclusion
- Action tools:
  - Successful rescheduling and subsequent reads
  - Invalid session IDs and unauthorized callers
  - Past sessions and notice-period violations
  - Monthly rescheduling limits
  - Coach escalation and feedback persistence
  - Unique action IDs and reset behavior
- System behavior:
  - Unknown tools and invalid arguments
  - Invalid dates and datetime values
  - Reset and action sequences
  - Temporary-directory isolation
  - Persistence failure rollback
- Supplied sample calls:
  - Every entry in `data/sample_calls.json` was exercised.

## QA Fixes

- Added deduplication for duplicate session IDs in `list_sessions`.
- Made `list_sessions` upcoming filtering require the `scheduled` status.
- Made action-log writes restore both runtime and original log state after partial persistence failure.
- Converted escalation and feedback logging failures into controlled `needs_clarification` responses.
- Added the Windows `tzdata` dependency and a regression test for rescheduling in the project virtual environment.
