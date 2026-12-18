def test_health(client):
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json()["ok"] is True


def test_tools_are_listed(client):
    response = client.get("/tools")
    assert response.status_code == 200
    assert len(response.json()["data"]["tools"]) == 8


def test_registry_contains_descriptions_and_argument_schemas(client):
    response = client.get("/tools")
    tools = response.json()["data"]["tools"]
    assert all(set(tool) == {"name", "description", "arguments_schema"} for tool in tools)
    assert all(tool["description"] for tool in tools)
    assert all(tool["arguments_schema"]["type"] == "object" for tool in tools)


def test_unknown_tool_uses_controlled_error(client):
    response = client.post("/tools/not_a_real_tool", json={
        "caller_id": "P001",
        "role": "parent",
        "args": {},
    })
    assert response.status_code == 404
    assert response.json()["ok"] is False
    assert response.json()["error"]["code"] == "not_found"


def test_list_students_for_parent(client):
    response = client.post("/tools/list_students", json={
        "caller_id": "P001",
        "role": "parent",
        "args": {},
    })
    assert response.status_code == 200
    data = response.json()["data"]["students"]
    assert [student["student_id"] for student in data] == ["ST001"]
    assert set(data[0]) == {"student_id", "name", "grade", "coach_id", "status"}


def test_list_students_name_filter_is_case_insensitive(client):
    response = client.post("/tools/list_students", json={
        "caller_id": "C01",
        "role": "coach",
        "args": {"name": "zoya"},
    })
    assert response.status_code == 200
    assert [student["student_id"] for student in response.json()["data"]["students"]] == ["ST012"]


def test_get_roadmap_authorized(client):
    response = client.post("/tools/get_roadmap", json={
        "caller_id": "ST001",
        "role": "teen",
        "args": {"student_id": "ST001"},
    })
    assert response.status_code == 200
    data = response.json()["data"]
    assert data["student_id"] == "ST001"
    assert data["goals"][0]["goal_id"] == "ST001-G1"


def test_get_roadmap_denies_other_teen(client):
    response = client.post("/tools/get_roadmap", json={
        "caller_id": "ST001",
        "role": "teen",
        "args": {"student_id": "ST002"},
    })
    assert response.status_code == 403
    assert response.json()["error"]["code"] == "forbidden"


def test_list_upcoming_sessions(client):
    response = client.post("/tools/list_sessions", json={
        "caller_id": "ST001",
        "role": "teen",
        "args": {"student_id": "ST001", "status": "upcoming"},
    })
    assert response.status_code == 200
    sessions = response.json()["data"]["sessions"]
    assert [session["session_id"] for session in sessions] == ["S001", "S016"]
    assert all("internal_note" not in session for session in sessions)
    assert all("summary_for_family" not in session for session in sessions)


def test_list_sessions_cancelled_status(client):
    response = client.post("/tools/list_sessions", json={
        "caller_id": "P005",
        "role": "parent",
        "args": {"student_id": "ST004", "status": "cancelled"},
    })
    assert response.status_code == 200
    assert [session["session_id"] for session in response.json()["data"]["sessions"]] == ["S009"]


def test_get_progress_inclusive_and_sorted(client):
    response = client.post("/tools/get_progress", json={
        "caller_id": "P012",
        "role": "parent",
        "args": {"student_id": "ST012", "from": "2026-11-01", "to": "2026-12-21"},
    })
    assert response.status_code == 200
    entries = response.json()["data"]["entries"]
    assert [entry["log_id"] for entry in entries] == ["L045", "L046", "L047", "L048"]


def test_get_progress_rejects_reversed_dates(client):
    response = client.post("/tools/get_progress", json={
        "caller_id": "P012",
        "role": "parent",
        "args": {"student_id": "ST012", "from": "2026-12-21", "to": "2026-11-01"},
    })
    assert response.status_code == 400
    assert response.json()["error"]["code"] == "invalid_request"


def test_search_faqs_exact_match_and_internal_filter(client):
    teen = client.post("/tools/search_faqs", json={
        "caller_id": "ST004",
        "role": "teen",
        "args": {"query": "how long is a mentor session"},
    })
    assert teen.status_code == 200
    assert teen.json()["data"]["results"][0]["faq_id"] == "F004"

    coach = client.post("/tools/search_faqs", json={
        "caller_id": "C01",
        "role": "coach",
        "args": {"query": "retention discount"},
    })
    assert coach.status_code == 200
    assert coach.json()["data"]["results"][0]["faq_id"] == "F020"


def test_internal_faq_hidden_from_teen(client):
    response = client.post("/tools/search_faqs", json={
        "caller_id": "ST004",
        "role": "teen",
        "args": {"query": "retention discount"},
    })
    assert response.status_code == 200
    faq_ids = [faq["faq_id"] for faq in response.json()["data"]["results"]]
    assert "F020" not in faq_ids
    assert "F021" not in faq_ids
