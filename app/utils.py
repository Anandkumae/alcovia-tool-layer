from datetime import date, datetime
from pathlib import Path
from typing import Optional
from zoneinfo import ZoneInfo


class DataError(Exception):
    """Base exception for application data failures."""

    code = "needs_clarification"


class NotFoundError(DataError):
    code = "not_found"

    def __init__(self, message: str = "Resource not found"):
        super().__init__(message)


class ForbiddenError(DataError):
    code = "forbidden"

    def __init__(self, message: str = "Caller is not authorized"):
        super().__init__(message)


class ValidationDataError(DataError):
    code = "invalid_request"

    def __init__(self, message: str = "Invalid request"):
        super().__init__(message)


class NeedsClarificationError(DataError):
    code = "needs_clarification"

    def __init__(self, message: str = "Additional information is required"):
        super().__init__(message)


def parse_datetime(value: str, timezone: Optional[ZoneInfo] = None) -> datetime:
    normalized = value.strip()
    if normalized.endswith("Z"):
        normalized = normalized[:-1] + "+00:00"

    try:
        parsed = datetime.fromisoformat(normalized)
    except ValueError:
        for fmt in ("%d/%m/%Y", "%Y/%m/%d"):
            try:
                parsed = datetime.strptime(normalized, fmt)
                break
            except ValueError:
                continue
        else:
            raise ValidationDataError(f"Invalid datetime: {value}")

    if parsed.tzinfo is None:
        if timezone is None:
            raise ValidationDataError(f"Datetime must include a timezone: {value}")
        parsed = parsed.replace(tzinfo=timezone)
    return parsed


def parse_date(value: str) -> date:
    normalized = value.strip()
    for fmt in ("%Y-%m-%d", "%d/%m/%Y"):
        try:
            return datetime.strptime(normalized, fmt).date()
        except ValueError:
            continue
    raise ValidationDataError(f"Invalid date: {value}")


def ensure_path_within(directory: Path, filename: str) -> Path:
    candidate = (directory / filename).resolve()
    root = directory.resolve()
    if candidate.parent != root:
        raise ValidationDataError("Only top-level data files are supported")
    return candidate
