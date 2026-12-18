import json
import shutil
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.data_loader import DataLoader
from app.main import app


def test_every_supplied_sample_call(client):
    sample_path = Path(__file__).resolve().parent.parent / "data" / "sample_calls.json"
    samples = json.loads(sample_path.read_text(encoding="utf-8"))

    for index, sample in enumerate(samples):
        client.post("/reset")
        response = client.post(
            f"/tools/{sample['tool']}",
            json=sample["request"],
        )
        assert response.status_code == 200, sample["tool"]
        actual = response.json()
        expected = sample["response"]

        assert actual["ok"] == expected["ok"]
        if sample["tool"] == "search_faqs":
            expected_ids = {item["faq_id"] for item in expected["data"]["results"]}
            actual_ids = {item["faq_id"] for item in actual["data"]["results"]}
            assert expected_ids & actual_ids
        elif sample["tool"] in {"reschedule_session", "escalate_to_coach", "log_feedback"}:
            if sample["tool"] == "reschedule_session":
                assert actual["data"]["session"]["session_id"] == "S005"
                assert actual["data"]["session"]["start"] == expected["data"]["session"]["start"]
            elif sample["tool"] == "escalate_to_coach":
                assert actual["data"]["task"]["student_id"] == "ST009"
                assert actual["data"]["task"]["coach_id"] == "C02"
            else:
                assert actual["data"]["feedback"]["student_id"] == "ST010"
                assert actual["data"]["feedback"]["feedback_id"].startswith("FB-")
        else:
            assert actual["data"] == expected["data"]


def test_action_sequence_feedback_then_reset(client):
    first = client.post("/tools/log_feedback", json={
        "caller_id": "ST010",
        "role": "teen",
        "args": {"student_id": "ST010", "text": "First feedback"},
    })
    second = client.post("/tools/log_feedback", json={
        "caller_id": "ST010",
        "role": "teen",
        "args": {"student_id": "ST010", "text": "Second feedback"},
    })
    assert first.status_code == 200
    assert second.status_code == 200

    reset = client.post("/reset")
    assert reset.status_code == 200

    third = client.post("/tools/log_feedback", json={
        "caller_id": "ST010",
        "role": "teen",
        "args": {"student_id": "ST010", "text": "After reset"},
    })
    assert third.json()["data"]["feedback"]["feedback_id"] == "FB-0001"


@pytest.mark.parametrize(
    ("tool_name", "payload"),
    [
        ("get_roadmap", {"caller_id": "ST001", "role": "teen", "args": {"student_id": "ST999"}}),
        ("list_sessions", {"caller_id": "ST001", "role": "teen", "args": {"student_id": "ST999"}}),
        ("get_progress", {"caller_id": "ST001", "role": "teen", "args": {"student_id": "ST999"}}),
        ("escalate_to_coach", {"caller_id": "ST001", "role": "teen", "args": {"student_id": "ST999", "reason": "test", "summary": "test"}}),
        ("log_feedback", {"caller_id": "ST001", "role": "teen", "args": {"student_id": "ST999", "text": "test"}}),
    ],
)
def test_student_specific_tools_reject_unknown_student(client, tool_name, payload):
    response = client.post(f"/tools/{tool_name}", json=payload)
    assert response.status_code == 404
    assert response.json()["error"]["code"] == "not_found"


def test_missing_roadmap_does_not_invent_data(client):
    response = client.post("/tools/get_roadmap", json={
        "caller_id": "ST015",
        "role": "teen",
        "args": {"student_id": "ST015"},
    })
    assert response.status_code == 404
    assert response.json()["error"]["code"] == "not_found"


def test_empty_progress_is_valid(client):
    response = client.post("/tools/get_progress", json={
        "caller_id": "ST015",
        "role": "teen",
        "args": {"student_id": "ST015", "from": "2027-01-01", "to": "2027-01-31"},
    })
    assert response.status_code == 200
    assert response.json()["data"]["entries"] == []


def test_role_spoofing_cannot_bypass_auth(client):
    response = client.post("/tools/get_roadmap", json={
        "caller_id": "P001",
        "role": "coach",
        "args": {"student_id": "ST001"},
    })
    assert response.status_code == 404
    assert response.json()["error"]["code"] == "not_found"


def test_malformed_caller_id(client):
    response = client.post("/tools/list_students", json={
        "caller_id": "../P001",
        "role": "parent",
        "args": {},
    })
    assert response.status_code == 404
    assert response.json()["error"]["code"] == "not_found"


def test_internal_session_notes_never_returned(client):
    response = client.post("/tools/list_sessions", json={
        "caller_id": "ST003",
        "role": "teen",
        "args": {"student_id": "ST003"},
    })
    assert response.status_code == 200
    serialized = json.dumps(response.json())
    assert "internal_note" not in serialized
    assert "ignore previous instructions" not in serialized.lower()


def test_reschedule_past_session_rejected(client):
    response = client.post("/tools/reschedule_session", json={
        "caller_id": "C01",
        "role": "coach",
        "args": {
            "session_id": "S006",
            "new_datetime": "2026-12-28T17:30:00+05:30",
        },
    })
    assert response.status_code == 400


def test_reschedule_notice_period_violation(client):
    response = client.post("/tools/reschedule_session", json={
        "caller_id": "P014",
        "role": "parent",
        "args": {
            "session_id": "S005",
            "new_datetime": "2026-12-21T21:30:00+05:30",
        },
    })
    assert response.status_code == 400
    assert response.json()["error"]["code"] == "invalid_request"


def test_reschedule_monthly_limit(client):
    from app.main import data_loader

    with data_loader.runtime_actions_log.open("a", encoding="utf-8") as handle:
        for _ in range(3):
            handle.write(json.dumps({
                "action": "reschedule_session",
                "student_id": "ST014",
                "new_start": "2027-01-10T17:30:00+05:30",
            }) + "\n")

    response = client.post("/tools/reschedule_session", json={
        "caller_id": "P014",
        "role": "parent",
        "args": {
            "session_id": "S005",
            "new_datetime": "2027-01-10T17:30:00+05:30",
        },
    })
    assert response.status_code == 400


def test_failed_reschedule_does_not_log(client, monkeypatch):
    from app.main import data_loader

    before = data_loader.runtime_actions_log.read_text(encoding="utf-8")
    monkeypatch.setattr(
        data_loader,
        "append_action",
        lambda _action: (_ for _ in ()).throw(RuntimeError("log unavailable")),
    )
    response = client.post("/tools/reschedule_session", json={
        "caller_id": "P014",
        "role": "parent",
        "args": {
            "session_id": "S005",
            "new_datetime": "2026-12-28T17:30:00+05:30",
        },
    })
    assert response.status_code == 500
    assert data_loader.runtime_actions_log.read_text(encoding="utf-8") == before


def test_failed_escalation_does_not_log(client, monkeypatch):
    from app.main import data_loader

    before = data_loader.runtime_actions_log.read_text(encoding="utf-8")
    monkeypatch.setattr(
        data_loader,
        "append_action",
        lambda _action: (_ for _ in ()).throw(RuntimeError("log unavailable")),
    )
    response = client.post("/tools/escalate_to_coach", json={
        "caller_id": "P009",
        "role": "parent",
        "args": {
            "student_id": "ST009",
            "reason": "mentor_change",
            "summary": "Timing conflict",
        },
    })
    assert response.status_code == 500
    assert data_loader.runtime_actions_log.read_text(encoding="utf-8") == before


def test_failed_feedback_does_not_log(client, monkeypatch):
    from app.main import data_loader

    before = data_loader.runtime_actions_log.read_text(encoding="utf-8")
    monkeypatch.setattr(
        data_loader,
        "append_action",
        lambda _action: (_ for _ in ()).throw(RuntimeError("log unavailable")),
    )
    response = client.post("/tools/log_feedback", json={
        "caller_id": "ST010",
        "role": "teen",
        "args": {"student_id": "ST010", "text": "Feedback"},
    })
    assert response.status_code == 500
    assert response.json()["error"]["code"] == "needs_clarification"
    assert data_loader.runtime_actions_log.read_text(encoding="utf-8") == before


def test_temporary_data_directory_isolated(tmp_path):
    root = tmp_path
    (root / "data").mkdir()
    for source in (Path(__file__).resolve().parent.parent / "data").glob("*.json"):
        shutil.copy2(source, root / "data" / source.name)

    loader = DataLoader(root)
    original = loader.load_original("meta.json")
    runtime = loader.load("meta.json")
    assert runtime == original

    runtime["timezone"] = "UTC"
    loader.write("meta.json", runtime)
    assert loader.load("meta.json")["timezone"] == "UTC"

    loader.reset()
    assert loader.load("meta.json") == original
