from typing import Iterable

from app.schemas import Caller
from app.utils import ForbiddenError, NotFoundError, ValidationDataError


VALID_ROLES = {"teen", "parent", "coach"}


def require_role(caller: Caller, allowed_roles: Iterable[str]) -> None:
    if caller.role not in set(allowed_roles):
        raise ForbiddenError("Caller role is not permitted")


def validate_caller(data_loader, caller_id: str, role: str) -> dict:
    if not caller_id or not str(caller_id).strip():
        raise ValidationDataError("caller_id is required")
    if role not in VALID_ROLES:
        raise ValidationDataError("Invalid role")

    caller_id = str(caller_id).strip()
    if role == "teen":
        records = data_loader.load("students.json")
        record = next((item for item in records if item.get("student_id") == caller_id), None)
        if record is None:
            raise NotFoundError("Caller was not found")
        return record

    if role == "parent":
        records = data_loader.load("parents.json")
        record = next((item for item in records if item.get("parent_id") == caller_id), None)
        if record is None:
            raise NotFoundError("Caller was not found")
        return record

    records = data_loader.load("coaches.json")
    record = next((item for item in records if item.get("coach_id") == caller_id), None)
    if record is None:
        raise NotFoundError("Caller was not found")
    return record


class AuthorizationService:
    def __init__(self, data_loader):
        self.data_loader = data_loader

    def validate_caller(self, caller: Caller) -> dict:
        return validate_caller(self.data_loader, caller.caller_id, caller.role)

    def get_student(self, student_id: str) -> dict:
        students = self.data_loader.load("students.json")
        return next((student for student in students if student["student_id"] == student_id), None)

    def can_access_student(self, caller: Caller, student_id: str) -> bool:
        validate_caller(self.data_loader, caller.caller_id, caller.role)
        student = self.get_student(student_id)
        if student is None:
            return False

        if caller.role == "teen":
            return caller.caller_id == student_id
        if caller.role == "parent":
            return caller.caller_id in student.get("parent_ids", [])
        if caller.role == "coach":
            coach = next(
                (item for item in self.data_loader.load("coaches.json")
                 if item.get("coach_id") == caller.caller_id),
                None,
            )
            if coach is None:
                return False
            return (
                caller.caller_id == student.get("coach_id")
                and student_id in coach.get("student_ids", [])
            )
        return False

    def require_student_access(self, caller: Caller, student_id: str) -> dict:
        return self.get_authorized_student(caller, student_id)

    def get_authorized_student(self, caller: Caller, student_id: str) -> dict:
        validate_caller(self.data_loader, caller.caller_id, caller.role)
        student = self.get_student(student_id)
        if student is None:
            raise NotFoundError("Student not found")
        if not self.can_access_student(caller, student_id):
            raise ForbiddenError("Caller is not authorized for this student")
        return student


def can_access_student(data_loader, caller: Caller, student_id: str) -> bool:
    return AuthorizationService(data_loader).can_access_student(caller, student_id)


def get_authorized_student(data_loader, caller: Caller, student_id: str) -> dict:
    return AuthorizationService(data_loader).get_authorized_student(caller, student_id)
