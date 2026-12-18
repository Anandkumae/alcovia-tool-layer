from abc import ABC, abstractmethod
from datetime import date, timedelta
import re

from app.auth import AuthorizationService
from app.data_loader import DataLoader
from app.schemas import Caller, ToolResponse
from app.utils import (
    DataError,
    NeedsClarificationError,
    NotFoundError,
    ValidationDataError,
    parse_date,
    parse_datetime,
)


class Tool(ABC):
    name: str
    description: str

    def __init__(self, data_loader: DataLoader):
        self.data_loader = data_loader

    @abstractmethod
    def execute(self, caller: Caller, args: dict) -> ToolResponse:
        raise NotImplementedError


class NotImplementedTool(Tool):
    def execute(self, caller: Caller, args: dict) -> ToolResponse:
        return ToolResponse(
            ok=False,
            error={"code": "NOT_IMPLEMENTED", "message": f"Tool '{self.name}' is not implemented yet"},
        )


def success(data: dict) -> ToolResponse:
    return ToolResponse(ok=True, data=data)


def require_only_args(args: dict, allowed: set[str]) -> None:
    if not isinstance(args, dict):
        raise ValidationDataError("args must be an object")
    unknown = set(args) - allowed
    if unknown:
        raise ValidationDataError(f"Unknown arguments: {', '.join(sorted(unknown))}")


class ListStudentsTool(Tool):
    name = "list_students"

    def execute(self, caller: Caller, args: dict) -> ToolResponse:
        require_only_args(args, {"name"})
        auth = AuthorizationService(self.data_loader)
        identity = auth.validate_caller(caller)
        students = self.data_loader.load("students.json")

        if caller.role == "teen":
            accessible = [student for student in students if student["student_id"] == caller.caller_id]
        elif caller.role == "parent":
            accessible = [
                student for student in students
                if caller.caller_id in student.get("parent_ids", [])
            ]
        else:
            assigned_ids = set(identity.get("student_ids", []))
            accessible = [
                student for student in students
                if student["student_id"] in assigned_ids
                and student.get("coach_id") == caller.caller_id
            ]

        name_filter = args.get("name")
        if name_filter is not None:
            if not isinstance(name_filter, str):
                raise ValidationDataError("name must be a string")
            needle = name_filter.strip().casefold()
            if needle:
                accessible = [
                    student for student in accessible
                    if needle in student["name"].casefold()
                ]

        output = [
            {
                "student_id": student["student_id"],
                "name": student["name"],
                "grade": student["grade"],
                "coach_id": student["coach_id"],
                "status": student["status"],
            }
            for student in accessible
        ]
        return success({"students": output})


class GetRoadmapTool(Tool):
    name = "get_roadmap"

    def execute(self, caller: Caller, args: dict) -> ToolResponse:
        require_only_args(args, {"student_id"})
        student_id = args.get("student_id")
        if not isinstance(student_id, str) or not student_id.strip():
            raise ValidationDataError("student_id is required")
        student_id = student_id.strip()

        auth = AuthorizationService(self.data_loader)
        auth.get_authorized_student(caller, student_id)

        roadmap = next(
            (item for item in self.data_loader.load("roadmaps.json")
             if item.get("student_id") == student_id),
            None,
        )
        if roadmap is None:
            raise NotFoundError("Roadmap not found")

        return success({
            "student_id": roadmap["student_id"],
            "updated_at": roadmap["updated_at"],
            "goals": roadmap["goals"],
        })


class ListSessionsTool(Tool):
    name = "list_sessions"

    def execute(self, caller: Caller, args: dict) -> ToolResponse:
        require_only_args(args, {"student_id", "status"})
        student_id = args.get("student_id")
        if not isinstance(student_id, str) or not student_id.strip():
            raise ValidationDataError("student_id is required")
        student_id = student_id.strip()

        status_filter = args.get("status")
        if status_filter is not None:
            if not isinstance(status_filter, str):
                raise ValidationDataError("status must be a string")
            status_filter = status_filter.strip().lower()
            if status_filter not in {"upcoming", "past", "scheduled", "completed", "cancelled"}:
                raise ValidationDataError(
                    "status must be one of: upcoming, past, scheduled, completed, cancelled"
                )

        auth = AuthorizationService(self.data_loader)
        auth.get_authorized_student(caller, student_id)

        now = self.data_loader.reference_now()
        sessions = [
            session for session in self.data_loader.load("sessions.json")
            if session.get("student_id") == student_id
        ]
        unique_sessions = {}
        for session in sessions:
            unique_sessions.setdefault(session["session_id"], session)
        sessions = list(unique_sessions.values())

        filtered = []
        for session in sessions:
            start = parse_datetime(session["start"], now.tzinfo)
            if status_filter == "upcoming":
                if start >= now and session["status"] == "scheduled":
                    filtered.append((start, session))
            elif status_filter == "past":
                if start < now:
                    filtered.append((start, session))
            elif status_filter is not None:
                if session["status"] == status_filter:
                    filtered.append((start, session))
            else:
                filtered.append((start, session))

        filtered.sort(key=lambda item: item[0])
        output = []
        for _, session in filtered:
            summary = session.get("summary_for_family")
            output.append({
                "session_id": session["session_id"],
                "student_id": session["student_id"],
                "type": session["type"],
                "mentor_name": session["mentor_name"],
                "start": session["start"],
                "duration_min": session["duration_min"],
                "status": session["status"],
                "summary": summary if summary not in (None, "") else None,
            })
        return success({"sessions": output})


class GetProgressTool(Tool):
    name = "get_progress"

    def execute(self, caller: Caller, args: dict) -> ToolResponse:
        require_only_args(args, {"student_id", "from", "to"})
        student_id = args.get("student_id")
        if not isinstance(student_id, str) or not student_id.strip():
            raise ValidationDataError("student_id is required")
        student_id = student_id.strip()

        from_value = args.get("from")
        to_value = args.get("to")
        lower: date | None = parse_date(from_value) if isinstance(from_value, str) and from_value else None
        upper: date | None = parse_date(to_value) if isinstance(to_value, str) and to_value else None

        if from_value is not None and not isinstance(from_value, str):
            raise ValidationDataError("from must be a date string")
        if to_value is not None and not isinstance(to_value, str):
            raise ValidationDataError("to must be a date string")
        if lower is not None and upper is not None and lower > upper:
            raise ValidationDataError("from must be on or before to")

        auth = AuthorizationService(self.data_loader)
        auth.get_authorized_student(caller, student_id)

        entries = []
        for entry in self.data_loader.load("progress_logs.json"):
            if entry.get("student_id", "").upper() != student_id.upper():
                continue
            entry_date = parse_date(entry["date"])
            if lower is not None and entry_date < lower:
                continue
            if upper is not None and entry_date > upper:
                continue
            entries.append((entry_date, entry))

        entries.sort(key=lambda item: item[0])
        output = [
            {
                "log_id": entry["log_id"],
                "student_id": entry["student_id"],
                "date": entry["date"],
                "text": entry["text"],
            }
            for _, entry in entries
        ]
        return success({"entries": output})


def normalize_text(value: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", value.casefold()).strip()


class SearchFaqsTool(Tool):
    name = "search_faqs"

    def execute(self, caller: Caller, args: dict) -> ToolResponse:
        require_only_args(args, {"query"})
        query = args.get("query")
        if not isinstance(query, str) or not query.strip():
            raise ValidationDataError("query is required")
        query = normalize_text(query)
        if not query:
            raise ValidationDataError("query must contain searchable text")

        faqs = self.data_loader.load("faqs.json")
        query_tokens = set(query.split())
        ranked = []

        for faq in faqs:
            if faq.get("audience") == "internal" and caller.role != "coach":
                continue

            question = normalize_text(faq["question"])
            answer = normalize_text(faq["answer"])
            combined = f"{question} {answer}"
            combined_tokens = set(combined.split())

            score = 0
            if query == question:
                score += 100
            if query in question:
                score += 50
            if query in answer:
                score += 30
            overlap = len(query_tokens & combined_tokens)
            score += overlap * 10

            if score > 0:
                try:
                    updated = parse_date(faq["updated_at"])
                except ValidationDataError:
                    updated = date.min
                ranked.append((score, updated, faq))

        ranked.sort(key=lambda item: (item[0], item[1]), reverse=True)
        output = [
            {
                "faq_id": faq["faq_id"],
                "question": faq["question"],
                "answer": faq["answer"],
                "updated_at": faq["updated_at"],
            }
            for _, _, faq in ranked
        ]
        return success({"results": output})


class RescheduleSessionTool(Tool):
    name = "reschedule_session"

    def execute(self, caller: Caller, args: dict) -> ToolResponse:
        require_only_args(args, {"session_id", "new_datetime"})

        session_id = args.get("session_id")
        new_datetime = args.get("new_datetime")
        if not isinstance(session_id, str) or not session_id.strip():
            raise ValidationDataError("session_id is required")
        if not isinstance(new_datetime, str) or not new_datetime.strip():
            raise ValidationDataError("new_datetime is required")
        if not re.match(
            r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d+)?(?:Z|[+-]\d{2}:\d{2})$",
            new_datetime.strip(),
        ):
            raise ValidationDataError(
                "new_datetime must be ISO 8601 and include timezone"
            )

        sessions = self.data_loader.load("sessions.json")
        session = next(
            (item for item in sessions if item.get("session_id") == session_id),
            None,
        )
        if session is None:
            raise NotFoundError("Session not found")
        if session.get("status") != "scheduled":
            raise ValidationDataError("Only scheduled sessions can be rescheduled")

        auth = AuthorizationService(self.data_loader)
        auth.get_authorized_student(caller, session["student_id"])

        now = self.data_loader.reference_now()
        try:
            target = parse_datetime(new_datetime, now.tzinfo)
        except ValidationDataError:
            raise

        if target.tzinfo is None:
            raise ValidationDataError("new_datetime must include a timezone")

        original_start = parse_datetime(session["start"], now.tzinfo)
        if original_start <= now:
            raise ValidationDataError("Past sessions cannot be rescheduled")
        if target <= now:
            raise ValidationDataError("new_datetime must be in the future")

        # F017 is the newer conflicting rescheduling policy.
        notice_period = timedelta(hours=12)
        if target - now < notice_period:
            raise ValidationDataError("Rescheduling requires at least 12 hours notice")

        monthly_limit = 3
        month_actions = self._reschedule_actions(session["student_id"], target.year, target.month)
        if len(month_actions) >= monthly_limit:
            raise ValidationDataError("Student has reached the monthly rescheduling limit")

        target_start = target.astimezone(now.tzinfo)
        duration = int(session.get("duration_min", 45))
        target_end = target_start + timedelta(minutes=duration)

        for other in sessions:
            if other.get("session_id") == session_id:
                continue
            if other.get("student_id") != session["student_id"]:
                continue
            if other.get("status") == "cancelled":
                continue
            other_start = parse_datetime(other["start"], now.tzinfo).astimezone(now.tzinfo)
            other_end = other_start + timedelta(minutes=int(other.get("duration_min", 45)))
            if target_start < other_end and target_end > other_start:
                raise NeedsClarificationError(
                    f"new_datetime conflicts with session {other['session_id']}"
                )

        updated_sessions = [
            {
                **item,
                "start": target.isoformat(),
            }
            if item.get("session_id") == session_id
            else item
            for item in sessions
        ]

        action = {
            "action": "reschedule_session",
            "timestamp": now.isoformat(),
            "session_id": session_id,
            "student_id": session["student_id"],
            "old_start": session["start"],
            "new_start": target.isoformat(),
        }

        try:
            self.data_loader.write("sessions.json", updated_sessions)
            self.data_loader.append_action(action)
        except Exception as exc:
            try:
                self.data_loader.write("sessions.json", sessions)
            except Exception:
                pass
            if isinstance(exc, DataError):
                raise exc
            raise DataError("Could not persist rescheduled session") from exc

        updated = next(
            item for item in updated_sessions
            if item.get("session_id") == session_id
        )
        return success({
            "session": {
                "session_id": updated["session_id"],
                "student_id": updated["student_id"],
                "type": updated["type"],
                "mentor_name": updated["mentor_name"],
                "start": updated["start"],
                "duration_min": updated["duration_min"],
                "status": updated["status"],
                "summary": (
                    updated.get("summary_for_family")
                    if updated.get("summary_for_family") not in (None, "")
                    else None
                ),
            }
        })

    def _reschedule_actions(self, student_id: str, year: int, month: int) -> list[dict]:
        path = self.data_loader.runtime_actions_log
        if not path.exists():
            return []
        actions = []
        try:
            with path.open("r", encoding="utf-8") as handle:
                for line in handle:
                    if not line.strip():
                        continue
                    try:
                        import json
                        action = json.loads(line)
                    except json.JSONDecodeError:
                        continue
                    if (
                        action.get("action") == "reschedule_session"
                        and action.get("student_id") == student_id
                    ):
                        new_start = action.get("new_start")
                        if isinstance(new_start, str):
                            parsed = parse_datetime(new_start)
                            if parsed.year == year and parsed.month == month:
                                actions.append(action)
        except OSError:
            return []
        return actions


class EscalateToCoachTool(Tool):
    name = "escalate_to_coach"

    def execute(self, caller: Caller, args: dict) -> ToolResponse:
        require_only_args(args, {"student_id", "reason", "summary"})
        student_id = args.get("student_id")
        reason = args.get("reason")
        summary = args.get("summary")

        if not isinstance(student_id, str) or not student_id.strip():
            raise ValidationDataError("student_id is required")
        if not isinstance(reason, str) or not reason.strip():
            raise ValidationDataError("reason is required")
        if len(reason.strip()) > 100:
            raise ValidationDataError("reason must be 100 characters or fewer")
        if not isinstance(summary, str) or not summary.strip():
            raise ValidationDataError("summary is required")
        if len(summary.strip()) > 2000:
            raise ValidationDataError("summary must be 2000 characters or fewer")

        auth = AuthorizationService(self.data_loader)
        student = auth.get_authorized_student(caller, student_id.strip())
        coach_id = student.get("coach_id")
        if not coach_id:
            raise NeedsClarificationError("Student has no assigned coach")

        action_id = self._next_action_id("T-", "task_id")
        action = {
            "action": "escalate_to_coach",
            "timestamp": self.data_loader.reference_now().isoformat(),
            "task_id": action_id,
            "student_id": student["student_id"],
            "coach_id": coach_id,
            "reason": reason.strip(),
            "summary": summary.strip(),
        }
        try:
            self.data_loader.append_action(action)
        except Exception as exc:
            if isinstance(exc, DataError):
                raise exc
            raise DataError("Could not persist coach escalation") from exc
        return success({
            "task": {
                "task_id": action_id,
                "student_id": student["student_id"],
                "coach_id": coach_id,
                "reason": reason.strip(),
            }
        })

    def _next_action_id(self, prefix: str, field: str) -> str:
        return _next_unique_id(self.data_loader, prefix, field)


class LogFeedbackTool(Tool):
    name = "log_feedback"

    def execute(self, caller: Caller, args: dict) -> ToolResponse:
        require_only_args(args, {"student_id", "text"})
        student_id = args.get("student_id")
        text = args.get("text")

        if not isinstance(student_id, str) or not student_id.strip():
            raise ValidationDataError("student_id is required")
        if not isinstance(text, str) or not text.strip():
            raise ValidationDataError("text is required")
        if len(text.strip()) > 2000:
            raise ValidationDataError("text must be 2000 characters or fewer")

        auth = AuthorizationService(self.data_loader)
        student = auth.get_authorized_student(caller, student_id.strip())

        feedback_id = self._next_action_id("FB-", "feedback_id")
        action = {
            "action": "log_feedback",
            "timestamp": self.data_loader.reference_now().isoformat(),
            "feedback_id": feedback_id,
            "student_id": student["student_id"],
            "text": text.strip(),
        }
        try:
            self.data_loader.append_action(action)
        except Exception as exc:
            if isinstance(exc, DataError):
                raise exc
            raise DataError("Could not persist feedback") from exc
        return success({
            "feedback": {
                "feedback_id": feedback_id,
                "student_id": student["student_id"],
            }
        })

    def _next_action_id(self, prefix: str, field: str) -> str:
        return _next_unique_id(self.data_loader, prefix, field)


def _next_unique_id(data_loader: DataLoader, prefix: str, field: str) -> str:
    used = set()
    path = data_loader.runtime_actions_log
    if path.exists():
        try:
            with path.open("r", encoding="utf-8") as handle:
                for line in handle:
                    if not line.strip():
                        continue
                    try:
                        import json
                        action = json.loads(line)
                    except json.JSONDecodeError:
                        continue
                    value = action.get(field)
                    if isinstance(value, str):
                        used.add(value)
        except OSError:
            pass

    number = 1
    while f"{prefix}{number:04d}" in used:
        number += 1
    return f"{prefix}{number:04d}"
