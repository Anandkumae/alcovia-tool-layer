from dataclasses import dataclass

from app.data_loader import DataLoader
from app.schemas import Caller, ToolRequest, ToolResponse
from app.utils import NotFoundError
from app.tools import (
    EscalateToCoachTool,
    GetProgressTool,
    GetRoadmapTool,
    LogFeedbackTool,
    ListSessionsTool,
    ListStudentsTool,
    RescheduleSessionTool,
    SearchFaqsTool,
    NotImplementedTool,
)


TOOL_NAMES = (
    "list_students",
    "get_roadmap",
    "list_sessions",
    "get_progress",
    "search_faqs",
    "reschedule_session",
    "escalate_to_coach",
    "log_feedback",
)


@dataclass(frozen=True)
class RegisteredTool:
    name: str
    description: str
    tool_class: type
    arguments_schema: dict


class ToolRegistry:
    def __init__(self, data_loader: DataLoader):
        self.data_loader = data_loader
        self.argument_schemas = {
            "list_students": {
                "type": "object",
                "properties": {
                    "name": {"type": "string", "description": "Optional case-insensitive name substring."}
                },
                "required": [],
                "additionalProperties": False,
            },
            "get_roadmap": {
                "type": "object",
                "properties": {"student_id": {"type": "string", "description": "Student ID to retrieve."}},
                "required": ["student_id"],
                "additionalProperties": False,
            },
            "list_sessions": {
                "type": "object",
                "properties": {
                    "student_id": {"type": "string", "description": "Student ID to retrieve."},
                    "status": {
                        "type": "string",
                        "enum": ["upcoming", "past", "scheduled", "completed", "cancelled"],
                        "description": "Optional session status or time filter.",
                    },
                },
                "required": ["student_id"],
                "additionalProperties": False,
            },
            "get_progress": {
                "type": "object",
                "properties": {
                    "student_id": {"type": "string", "description": "Authorized student ID."},
                    "from": {"type": "string", "format": "date", "description": "Optional inclusive start date (YYYY-MM-DD)."},
                    "to": {"type": "string", "format": "date", "description": "Optional inclusive end date (YYYY-MM-DD)."},
                },
                "required": ["student_id"],
                "additionalProperties": False,
            },
            "search_faqs": {
                "type": "object",
                "properties": {"query": {"type": "string", "minLength": 1, "description": "FAQ question or topic to search."}},
                "required": ["query"],
                "additionalProperties": False,
            },
            "reschedule_session": {
                "type": "object",
                "properties": {
                    "session_id": {"type": "string", "description": "ID of a scheduled session."},
                    "new_datetime": {
                        "type": "string",
                        "format": "date-time",
                        "description": "Timezone-aware ISO 8601 replacement time.",
                    },
                },
                "required": ["session_id", "new_datetime"],
                "additionalProperties": False,
            },
            "escalate_to_coach": {
                "type": "object",
                "properties": {
                    "student_id": {"type": "string", "description": "Authorized student ID."},
                    "reason": {"type": "string", "maxLength": 100, "description": "Short escalation reason."},
                    "summary": {"type": "string", "minLength": 1, "maxLength": 2000, "description": "Escalation summary supplied by the caller."},
                },
                "required": ["student_id", "reason", "summary"],
                "additionalProperties": False,
            },
            "log_feedback": {
                "type": "object",
                "properties": {
                    "student_id": {"type": "string", "description": "Authorized student ID."},
                    "text": {"type": "string", "minLength": 1, "maxLength": 2000, "description": "Student feedback text."},
                },
                "required": ["student_id", "text"],
                "additionalProperties": False,
            },
        }
        descriptions = {
            "list_students": "Use to list only students accessible to the caller. Supports optional case-insensitive name filtering.",
            "get_roadmap": "Use to retrieve a student's goals and milestones. Requires authorization and a known student_id.",
            "list_sessions": "Use to retrieve a student's sessions. Supports upcoming, past, scheduled, completed, or cancelled filters.",
            "get_progress": "Use to retrieve authorized progress entries, optionally bounded by inclusive from/to dates.",
            "search_faqs": "Use to answer general Alcovia questions. It excludes internal FAQs unless the caller is a coach and may return conflicting policies separately.",
            "reschedule_session": "Use only for an authorized caller's scheduled session when policy notice, monthly limits, and conflict checks are satisfied. Requires timezone-aware ISO 8601 datetime.",
            "escalate_to_coach": "Use to create an escalation task for a student's assigned coach. Requires student_id, reason, and summary; no notification is sent.",
            "log_feedback": "Use to record feedback for the authorized student. Requires student_id and non-empty text; no notification is sent.",
        }
        read_tools = {
            "list_students": ListStudentsTool,
            "get_roadmap": GetRoadmapTool,
            "list_sessions": ListSessionsTool,
            "get_progress": GetProgressTool,
            "search_faqs": SearchFaqsTool,
        }
        action_tools = {
            "reschedule_session": RescheduleSessionTool,
            "escalate_to_coach": EscalateToCoachTool,
            "log_feedback": LogFeedbackTool,
        }
        implemented_tools = {**read_tools, **action_tools}
        self._tools = {
            name: RegisteredTool(
                name=name,
                description=descriptions[name],
                tool_class=implemented_tools[name],
                arguments_schema=self.argument_schemas[name],
            )
            if name in implemented_tools
            else RegisteredTool(
                name=name,
                description="Reserved for future implementation",
                tool_class=NotImplementedTool,
                arguments_schema={"type": "object", "properties": {}, "required": [], "additionalProperties": False},
            )
            for name in TOOL_NAMES
        }

    def names(self) -> list[str]:
        return [
            {
                "name": registration.name,
                "description": registration.description,
                "arguments_schema": registration.arguments_schema,
            }
            for registration in self._tools.values()
        ]

    def get(self, name: str) -> RegisteredTool | None:
        return self._tools.get(name)

    def invoke(self, name: str, request: ToolRequest) -> ToolResponse:
        registration = self.get(name)
        if registration is None:
            raise NotFoundError(f"Unknown tool: {name}")
        tool = registration.tool_class(self.data_loader)
        tool.name = name
        tool.description = registration.description
        caller = Caller(caller_id=request.caller_id, role=request.role)
        return tool.execute(caller, request.args)
