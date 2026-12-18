from datetime import datetime

from app.data_loader import DataLoader
from app.utils import parse_date, parse_datetime


def test_reference_time_comes_from_meta_not_system_clock():
    now = DataLoader().reference_now()
    assert isinstance(now, datetime)
    assert now.tzinfo is not None
    assert now.isoformat() == "2026-12-21T10:00:00+05:30"


def test_mixed_date_formats_are_supported():
    assert parse_date("2026-12-21").isoformat() == "2026-12-21"
    assert parse_date("21/12/2026").isoformat() == "2026-12-21"
    assert parse_datetime("2026-12-21T10:00:00+05:30").tzinfo is not None
