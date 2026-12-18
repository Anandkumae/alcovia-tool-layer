import pytest

from app.auth import AuthorizationService, get_authorized_student, validate_caller
from app.data_loader import DataLoader
from app.schemas import Caller
from app.utils import ForbiddenError, NotFoundError, ValidationDataError


def test_parent_can_access_owned_student():
    auth = AuthorizationService(DataLoader())
    caller = Caller(caller_id="P001", role="parent")
    assert auth.can_access_student(caller, "ST001")


def test_parent_cannot_access_another_student():
    auth = AuthorizationService(DataLoader())
    caller = Caller(caller_id="P001", role="parent")
    assert not auth.can_access_student(caller, "ST002")


def test_authorized_teen():
    auth = AuthorizationService(DataLoader())
    caller = Caller(caller_id="ST001", role="teen")
    assert auth.get_authorized_student(caller, "ST001")["student_id"] == "ST001"


def test_teen_cannot_access_another_student():
    auth = AuthorizationService(DataLoader())
    caller = Caller(caller_id="ST001", role="teen")
    with pytest.raises(ForbiddenError):
        auth.get_authorized_student(caller, "ST002")


def test_authorized_coach():
    auth = AuthorizationService(DataLoader())
    caller = Caller(caller_id="C01", role="coach")
    assert auth.get_authorized_student(caller, "ST001")["student_id"] == "ST001"


def test_coach_cannot_access_unassigned_student():
    auth = AuthorizationService(DataLoader())
    caller = Caller(caller_id="C01", role="coach")
    with pytest.raises(ForbiddenError):
        auth.get_authorized_student(caller, "ST003")


def test_unknown_caller():
    with pytest.raises(NotFoundError):
        validate_caller(DataLoader(), "P999", "parent")


def test_invalid_role():
    with pytest.raises(ValidationDataError):
        validate_caller(DataLoader(), "P001", "admin")


def test_missing_caller_identity():
    with pytest.raises(ValidationDataError):
        validate_caller(DataLoader(), "", "parent")


def test_multiple_parents_linked_to_one_student():
    auth = AuthorizationService(DataLoader())
    assert auth.can_access_student(Caller(caller_id="P006", role="parent"), "ST008")
    assert auth.can_access_student(Caller(caller_id="P007", role="parent"), "ST008")


def test_unknown_student():
    auth = AuthorizationService(DataLoader())
    caller = Caller(caller_id="P001", role="parent")
    with pytest.raises(NotFoundError):
        auth.get_authorized_student(caller, "ST999")


def test_role_must_match_caller_identity():
    auth = AuthorizationService(DataLoader())
    caller = Caller(caller_id="P001", role="teen")
    with pytest.raises(NotFoundError):
        auth.get_authorized_student(caller, "ST001")


def test_service_validate_caller():
    auth = AuthorizationService(DataLoader())
    caller = Caller(caller_id="C02", role="coach")
    assert auth.validate_caller(caller)["coach_id"] == "C02"
