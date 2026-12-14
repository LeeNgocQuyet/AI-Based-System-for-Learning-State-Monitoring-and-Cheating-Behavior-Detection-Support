from __future__ import annotations

from fastapi.testclient import TestClient

from app.main import app


def test_class_sessions_sync_lifecycle():
    client = TestClient(app)

    create_resp = client.post(
        "/api/v1/class-sessions",
        json={
            "id": "S_TEST_SYNC_1",
            "course_id": "C001",
            "type": "Phiên học",
            "title": "Phiên đồng bộ thử nghiệm",
            "duration": 60,
            "teacher_name": "ThS. Nguyễn Minh Khôi",
        },
    )
    assert create_resp.status_code == 200
    created = create_resp.json()["data"]
    assert created["id"] == "S_TEST_SYNC_1"
    assert created["status"] == "Đang diễn ra"

    list_resp = client.get("/api/v1/class-sessions")
    assert list_resp.status_code == 200
    items = list_resp.json()["data"]
    assert any(item["id"] == "S_TEST_SYNC_1" for item in items)

    join_resp = client.post(
        "/api/v1/class-sessions/S_TEST_SYNC_1/join",
        json={"student_id": "2420001", "student_name": "Nguyễn Minh An"},
    )
    assert join_resp.status_code == 200
    joined = join_resp.json()["data"]
    assert len(joined["participants"]) == 1
    assert joined["participants"][0]["studentId"] == "2420001"

    end_resp = client.post("/api/v1/class-sessions/S_TEST_SYNC_1/end")
    assert end_resp.status_code == 200
    assert end_resp.json()["data"]["status"] == "Đã kết thúc"
