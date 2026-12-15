from __future__ import annotations

from uuid import UUID

import pytest

from app.api.v1.class_sessions import reset_class_sessions
from app.models import InstructorSessionAccess


@pytest.fixture(autouse=True)
def _clean_class_sessions():
    reset_class_sessions()
    yield
    reset_class_sessions()


def test_only_instructor_can_open_and_end_class_session(test_context):
    ctx = test_context
    client = ctx["client"]
    instructor_headers = {"Authorization": f"Bearer {ctx['instructor_token']}"}
    learner_headers = {"Authorization": f"Bearer {ctx['learner_a_token']}"}

    # Learner cannot open a class session
    denied_open = client.post(
        "/api/v1/class-sessions",
        json={
            "id": "S_CLASS_1",
            "course_id": "C001",
            "type": "Phiên thi",
            "title": "Thi giữa kỳ",
            "duration": 60,
        },
        headers=learner_headers,
    )
    assert denied_open.status_code == 403

    # Instructor opens class session
    opened = client.post(
        "/api/v1/class-sessions",
        json={
            "id": "S_CLASS_1",
            "course_id": "C001",
            "type": "Phiên thi",
            "title": "Thi giữa kỳ",
            "duration": 60,
        },
        headers=instructor_headers,
    )
    assert opened.status_code == 200, opened.text
    assert opened.json()["data"]["status"] == "Đang diễn ra"

    # Learner creates monitoring session and joins class session
    created = client.post("/api/v1/sessions", json={"session_type": "EXAM"}, headers=learner_headers)
    assert created.status_code == 201
    backend_session_id = created.json()["data"]["session_id"]

    joined = client.post(
        "/api/v1/class-sessions/S_CLASS_1/join",
        json={
            "student_id": "2420001",
            "student_name": "Nguyễn Minh An",
            "backend_session_id": backend_session_id,
        },
        headers=learner_headers,
    )
    assert joined.status_code == 200, joined.text
    assert len(joined.json()["data"]["participants"]) == 1

    # Learner leaving does NOT end the class session
    left = client.post(
        "/api/v1/class-sessions/S_CLASS_1/leave",
        json={"student_id": "2420001"},
        headers=learner_headers,
    )
    assert left.status_code == 200
    assert left.json()["data"]["status"] == "Đang diễn ra"
    assert left.json()["data"]["participants"][0]["status"] == "left"

    # Learner cannot end an EXAM session or class-linked session
    denied_end_class = client.post("/api/v1/class-sessions/S_CLASS_1/end", headers=learner_headers)
    assert denied_end_class.status_code == 403
    denied_end_session = client.post(f"/api/v1/sessions/{backend_session_id}/end", headers=learner_headers)
    assert denied_end_session.status_code == 403

    # Instructor ends class session -> both class session and linked backend session become ENDED
    with client.websocket_connect(f"/api/v1/ws/sessions/{backend_session_id}?token={ctx['learner_a_token']}") as ws:
        assert ws.receive_json()["type"] == "connection.ready"
        ended = client.post("/api/v1/class-sessions/S_CLASS_1/end", headers=instructor_headers)
        assert ended.status_code == 200, ended.text
        assert ended.json()["data"]["status"] == "Đã kết thúc"
        ws_msg = ws.receive_json()
        assert ws_msg["type"] == "session.ended"
        assert ws_msg["ended_by"] == "INSTRUCTOR"

    session_state = client.get(f"/api/v1/sessions/{backend_session_id}", headers=learner_headers)
    assert session_state.status_code == 200
    assert session_state.json()["data"]["status"] == "ENDED"


def test_instructor_can_end_granted_learning_session_and_learner_cannot_end_linked_learning_session(test_context):
    ctx = test_context
    client = ctx["client"]
    instructor_headers = {"Authorization": f"Bearer {ctx['instructor_token']}"}
    learner_headers = {"Authorization": f"Bearer {ctx['learner_a_token']}"}

    client.post(
        "/api/v1/class-sessions",
        json={"id": "S_LEARN_1", "course_id": "C001", "type": "Phiên học", "title": "Buổi 1", "duration": 45},
        headers=instructor_headers,
    )
    created = client.post("/api/v1/sessions", json={"session_type": "LEARNING"}, headers=learner_headers)
    sid = created.json()["data"]["session_id"]
    client.post(
        "/api/v1/class-sessions/S_LEARN_1/join",
        json={"student_id": "2420001", "student_name": "An", "backend_session_id": sid},
        headers=learner_headers,
    )

    # Learner cannot end a teacher-opened class learning session
    assert client.post(f"/api/v1/sessions/{sid}/end", headers=learner_headers).status_code == 403

    # Ensure instructor has grant and can end via /sessions/{id}/end directly
    if ctx["db"].get(InstructorSessionAccess, (ctx["instructor"].user_id, UUID(sid))) is None:
        ctx["db"].add(InstructorSessionAccess(instructor_id=ctx["instructor"].user_id, session_id=UUID(sid)))
        ctx["db"].commit()
    ended = client.post(f"/api/v1/sessions/{sid}/end", headers=instructor_headers)
    assert ended.status_code == 200
    assert ended.json()["data"]["status"] == "ENDED"
