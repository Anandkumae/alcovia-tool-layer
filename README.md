# Alcovia AI Assistant Tool Layer

## Overview

FastAPI backend implementing eight read and action tools over the supplied
synthetic JSON datasets. Runtime mutations are isolated from the original
dataset and can be restored with `/reset`.

## Stack

Python, FastAPI, Pydantic, JSON persistence, Pytest, Uvicorn.
The `tzdata` dependency supplies IANA timezone rules on Windows.

## Installation

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

## Start

```powershell
python -m uvicorn app.main:app --reload
```

Open Swagger at `http://127.0.0.1:8000/docs`. If port 8000 is occupied,
start on another port, for example:

```powershell
python -m uvicorn app.main:app --reload --port 8001
```

Then open `http://127.0.0.1:8001/docs`.

### Getting a tool response in Swagger

1. Open Swagger and expand **POST `/tools/{tool_name}`**.
2. Click **Try it out**. In the required `tool_name` field enter only a tool
   name, such as `list_students` (not `/tools/list_students`).
3. Replace the request-body placeholders and click **Execute**. For example:

```json
{
  "caller_id": "P001",
  "role": "parent",
  "args": {}
}
```

The response appears below the operation under **Server response → Response
body**. Swagger's default `"string"` caller ID is only a placeholder, not a
valid identity; it produces `404` with `{"code":"not_found","message":"Caller
was not found"}`. Use a real caller from the data: `P001`/`parent`,
`ST001`/`teen`, or `C01`/`coach`. The caller's role must match the identity.
For student-specific tools, include the requested `student_id` inside `args`;
authorization is still checked against the caller.

### Example: reschedule a session

The screenshot request is valid; it is not an error. This example uses teen
`ST001` to reschedule their scheduled session `S001`:

```json
{
  "caller_id": "ST001",
  "role": "teen",
  "args": {
    "session_id": "S001",
    "new_datetime": "2026-12-25T15:00:00+05:30"
  }
}
```

In Swagger, set `tool_name` to `reschedule_session`. The datetime must include
its timezone. This request meets the 12-hour notice rule and has no conflicting
session; it returns `200` with the updated session in `data.session`. To check
that the change persists, call `list_sessions` using `ST001`/`teen` and
`args: {"student_id":"ST001","status":"upcoming"}`; session `S001` should show
the new start time. Use `POST /reset` to restore the original sample data.
If Swagger returns a generic `500` (`needs_clarification`), the server caught
an unexpected exception; the response intentionally hides details. Read the
Uvicorn terminal traceback for the cause. If it says
`ZoneInfoNotFoundError: Asia/Kolkata`, install the dependencies with
`python -m pip install -r requirements.txt` and restart Uvicorn; `tzdata`
provides the timezone database needed on Windows. The exact example above is
covered by the automated tests and should return `200`.

## API

- `POST /tools/{tool_name}`: execute a tool.
- `GET /tools`: list all tools and argument JSON Schemas.
- `POST /reset`: restore original runtime data and clear action logs.
- `GET /`: not defined; a 404 at the root URL is expected.

## Tools

`list_students`, `get_roadmap`, `list_sessions`, `get_progress`,
`search_faqs`, `reschedule_session`, `escalate_to_coach`, `log_feedback`.

## Architecture and decisions

- Authorization is centralized in `app/auth.py`; callers may access only
  their own student, linked students, or assigned students.
- Internal session notes and internal FAQs are never returned to unauthorized callers.
- Business time comes exclusively from `meta.json`.
- Original JSON files are immutable; mutations use `data/runtime/`.
- Conflicting reschedule FAQs are resolved using the newer F017 policy:
  12-hour notice and 3 reschedules per student per month.
- Conflicting FAQ entries are returned separately rather than merged.
- The action logger records successful reschedules, escalations, and feedback;
  it sends no notifications.

## Dataset observations

The data contains mixed progress date formats, timezone-aware and UTC session
timestamps, duplicate S057, conflicting rescheduling FAQs, and sensitive
internal fields. These are handled without changing source JSON.

## Tests

```powershell
python -m pytest -v
```
