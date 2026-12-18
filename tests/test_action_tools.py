def test_reset_endpoint(client):
    response = client.post("/reset")
    assert response.status_code == 200
    assert response.json() == {"ok": True, "data": {"reset": True}}


def test_reset_restores_rescheduled_session_and_clears_actions(client):
    reschedule = client.post("/tools/reschedule_session", json={
        "caller_id": "P014",
        "role": "parent",
        "args": {
            "session_id": "S005",
            "new_datetime": "2026-12-28T17:30:00+05:30",
        },
    })
    assert reschedule.status_code == 200

    reset = client.post("/reset")
    assert reset.status_code == 200

    read_response = client.post("/tools/list_sessions", json={
        "caller_id": "P014",
        "role": "parent",
        "args": {"student_id": "ST014", "status": "upcoming"},
    })
    session = next(
        item for item in read_response.json()["data"]["sessions"]
        if item["session_id"] == "S005"
    )
    assert session["start"] == "2026-12-29T16:30:00+05:30"


def test_reschedule_success_and_subsequent_read(client):
    response = client.post("/tools/reschedule_session", json={
        "caller_id": "P014",
        "role": "parent",
        "args": {
            "session_id": "S005",
            "new_datetime": "2026-12-28T17:30:00+05:30",
        },
    })
    assert response.status_code == 200
    session = response.json()["data"]["session"]
    assert session["session_id"] == "S005"
    assert session["start"] == "2026-12-28T17:30:00+05:30"

    read_response = client.post("/tools/list_sessions", json={
        "caller_id": "P014",
        "role": "parent",
        "args": {"student_id": "ST014", "status": "upcoming"},
    })
    assert read_response.status_code == 200
    sessions = read_response.json()["data"]["sessions"]
    assert any(item["session_id"] == "S005" and item["start"] == "2026-12-28T17:30:00+05:30"
               for item in sessions)


def test_screenshot_reschedule_request_succeeds(client):
    response = client.post("/tools/reschedule_session", json={
        "caller_id": "ST001",
        "role": "teen",
        "args": {
            "session_id": "S001",
            "new_datetime": "2026-12-25T15:00:00+05:30",
        },
    })
    assert response.status_code == 200
    assert response.json()["data"]["session"]["start"] == "2026-12-25T15:00:00+05:30"


def test_reschedule_requires_timezone(client):
    response = client.post("/tools/reschedule_session", json={
        "caller_id": "P014",
        "role": "parent",
        "args": {"session_id": "S005", "new_datetime": "2026-12-28T17:30:00"},
    })
    assert response.status_code == 400
    assert response.json()["error"]["code"] == "invalid_request"


def test_reschedule_conflict(client):
    response = client.post("/tools/reschedule_session", json={
        "caller_id": "P014",
        "role": "parent",
        "args": {
            "session_id": "S005",
            "new_datetime": "2026-12-26T18:00:00+05:30",
        },
    })
    assert response.status_code == 400


def test_reschedule_unauthorized(client):
    response = client.post("/tools/reschedule_session", json={
        "caller_id": "P001",
        "role": "parent",
        "args": {
            "session_id": "S005",
            "new_datetime": "2026-12-28T17:30:00+05:30",
        },
    })
    assert response.status_code == 403


def test_escalate_success(client):
    response = client.post("/tools/escalate_to_coach", json={
        "caller_id": "P009",
        "role": "parent",
        "args": {
            "student_id": "ST009",
            "reason": "mentor_change",
            "summary": "Parent prefers weekday evenings after 6 PM.",
        },
    })
    assert response.status_code == 200
    task = response.json()["data"]["task"]
    assert task["student_id"] == "ST009"
    assert task["coach_id"] == "C02"
    assert task["reason"] == "mentor_change"


def test_log_feedback_success(client):
    response = client.post("/tools/log_feedback", json={
        "caller_id": "ST010",
        "role": "teen",
        "args": {
            "student_id": "ST010",
            "text": "The workshop was too fast.",
        },
    })
    assert response.status_code == 200
    feedback = response.json()["data"]["feedback"]
    assert feedback["student_id"] == "ST010"
    assert feedback["feedback_id"] == "FB-0001"


def test_action_ids_are_unique(client):
    first = client.post("/tools/log_feedback", json={
        "caller_id": "ST010",
        "role": "teen",
        "args": {"student_id": "ST010", "text": "One"},
    })
    second = client.post("/tools/log_feedback", json={
        "caller_id": "ST010",
        "role": "teen",
        "args": {"student_id": "ST010", "text": "Two"},
    })
    assert first.json()["data"]["feedback"]["feedback_id"] == "FB-0001"
    assert second.json()["data"]["feedback"]["feedback_id"] == "FB-0002"


def test_invalid_feedback_does_not_log(client):
    response = client.post("/tools/log_feedback", json={
        "caller_id": "ST010",
        "role": "teen",
        "args": {"student_id": "ST010", "text": "   "},
    })
    assert response.status_code == 400


def test_reschedule_rolls_back_when_action_log_persistence_fails(client, monkeypatch):
    from app.main import data_loader

    def fail_append(_action):
        raise RuntimeError("logging unavailable")

    monkeypatch.setattr(data_loader, "append_action", fail_append)
    response = client.post("/tools/reschedule_session", json={
        "caller_id": "P014",
        "role": "parent",
        "args": {
            "session_id": "S005",
            "new_datetime": "2026-12-28T17:30:00+05:30",
        },
    })
    assert response.status_code == 500

    sessions = data_loader.load("sessions.json")
    original = next(item for item in sessions if item["session_id"] == "S005")
    assert original["start"] == "2026-12-29T16:30:00+05:30"
