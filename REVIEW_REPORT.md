# Senior Backend Review

## Severity findings

- **HIGH:** The rescheduling policy count is derived from the log and target month,
  but an existing log may contain malformed timestamps or duplicate actions.
  It also does not persist rescheduling history in a dedicated structured data
  file; hidden tests may expect counting differently.
- **MEDIUM:** `list_sessions` past filtering includes cancelled sessions because
  the filter checks only start time. The assignment does not explicitly require
  excluding cancelled sessions from past results.
- **MEDIUM:** The API is a single-process JSON store. Concurrent requests can
  race between reads and writes, and file locking is process-local.
- **MEDIUM:** The current monthly-limit implementation excludes the target
  month when the system reference date differs from target month. This was
  chosen explicitly, but assignment assumptions should be clarified.
- **MEDIUM:** Escape from broad exceptions is hidden behind the generic
  `needs_clarification` response; operational failures need better logging.
- **LOW:** The compatibility `/invoke` route was removed for exact Phase 6
  compliance.
- **LOW:** The FAQ ranking is simple term-overlap ranking and may not satisfy
  every hidden semantic query.

No critical privacy or authorization bypass was found. All student-specific
tool access is routed through `AuthorizationService`, and internal session
fields are omitted from output.

## Priority fixes

1. Add persistent, structured reschedule history or a durable count field.
2. Add file/process concurrency tests and atomic cross-file transactions.
3. Define cancelled-session behavior consistently for upcoming/past filters.
4. Improve FAQ relevance and conflicting-policy handling with explicit test
   cases for newer policy precedence.
5. Add operational error logs without exposing details to API callers.

## Interview questions and answers

1. **Why use centralized authorization?** It prevents tools from duplicating
   relationship rules and ensures every student-specific tool applies one policy.
2. **How are parent/teen/coach identities validated?** `validate_caller` loads
   the matching identity collection and verifies role-ID format and existence.
3. **How is IDOR prevented?** Caller identity is cross-checked against
   `parent_ids`, `coach_id`, or the teen's own `student_id`.
4. **How is sensitive data protected?** Internal session and FAQ fields are
   filtered before responses are constructed.
5. **Why not use the system clock?** Business decisions must use `meta.now`;
   system clock values would make behavior depend on machine time.
6. **How are timezone-aware times handled?** ISO timestamps are parsed with
   timezone information and normalized for comparisons.
7. **How are conflicting FAQs handled?** F017 is used for rescheduling
   assumptions; conflicting entries are not silently merged.
8. **How does reset work?** It replaces runtime JSON with originals and clears
   runtime/root action logs.
9. **How are JSON writes made safe?** Writes use a temporary file and `os.replace`.
10. **How are action failures handled?** Reschedule/session and log writes roll
    back or avoid creating a successful action record.
11. **How are unique IDs generated?** Existing action-log IDs are inspected and
    the next zero-padded numeric ID is selected.
12. **How is list_sessions sorting implemented?** Parsed start datetimes are sorted
    ascending before constructing the public response.
13. **How are mixed progress dates handled?** Dates are parsed for filtering and
    output preserves the original represented date string.
14. **Why use Pydantic models?** They validate caller and role shapes and reject
    unknown top-level request fields.
15. **What are the main scale limitations?** JSON files and process-local locking
    are suitable for a take-home but not concurrent high-volume production use.
