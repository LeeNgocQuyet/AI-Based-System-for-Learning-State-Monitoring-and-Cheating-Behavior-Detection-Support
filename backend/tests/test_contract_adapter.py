from __future__ import annotations

from datetime import datetime, timedelta, timezone


def _draft_payload(
    *,
    session_id: str,
    event_id: str = "evt-draft-001",
    event_type: str = "EYES_CLOSED",
    source: str = "webcam",
    duration_ms: int = 2600,
):
    started = datetime.now(timezone.utc) + timedelta(milliseconds=100)
    ended = started + timedelta(milliseconds=duration_ms)
    started_iso = started.isoformat().replace("+00:00", "Z")
    ended_iso = ended.isoformat().replace("+00:00", "Z")
    return {
        "schema_version": "0.1.0-draft",
        "schema_status": "DRAFT",
        "is_synthetic": False,
        "session_id": session_id,
        "source_id": "cam-01",
        "timestamp": ended_iso,
        "source": source,
        "event_id": event_id,
        "event_type": event_type,
        "started_at": started_iso,
        "ended_at": ended_iso,
        "start_offset_ms": 0,
        "end_offset_ms": duration_ms,
        "duration_ms": duration_ms,
        "severity": None,
        "evidence": {"first_sequence": 1, "last_sequence": 26},
    }


class TestDraftContractAdapter:
    def test_draft_learning_event_adapts_and_is_idempotent(self, test_context):
        client = test_context["client"]
        s_res = client.post(
            "/api/v1/sessions",
            json={"session_type": "LEARNING"},
            headers={"Authorization": f"Bearer {test_context['learner_a_token']}"},
        )
        assert s_res.status_code == 201
        session_id = s_res.json()["data"]["session_id"]

        payload = _draft_payload(session_id=session_id, event_id="evt-eyes-001", event_type="EYES_CLOSED")
        res1 = client.post(
            f"/api/v1/sessions/{session_id}/events/draft",
            json=payload,
            headers={"Authorization": f"Bearer {test_context['ai_learning_token']}"},
        )
        assert res1.status_code == 201, res1.text
        data = res1.json()["data"]
        assert data["event_type"] == "EYES_CLOSED_LONG"
        assert data["source"] == "AI_LEARNING"
        assert data["schema_version"] == "1.0.0"
        assert data["metadata"]["draft_event_type"] == "EYES_CLOSED"
        assert data["metadata"]["evidence"] == {"first_sequence": 1, "last_sequence": 26}

        # Exact retry -> 200 OK (idempotent)
        res2 = client.post(
            f"/api/v1/sessions/{session_id}/events/draft",
            json=payload,
            headers={"Authorization": f"Bearer {test_context['ai_learning_token']}"},
        )
        assert res2.status_code == 200
        assert res2.json()["data"]["event_id"] == data["event_id"]

        # Same event_id with modified duration_ms -> 409 Conflict
        modified = dict(payload)
        modified["duration_ms"] = 4000
        res3 = client.post(
            f"/api/v1/sessions/{session_id}/events/draft",
            json=modified,
            headers={"Authorization": f"Bearer {test_context['ai_learning_token']}"},
        )
        assert res3.status_code == 409

    def test_draft_exam_and_browser_events(self, test_context, monkeypatch):
        from types import SimpleNamespace
        import app.services.event_service as event_service

        monkeypatch.setattr(
            event_service,
            "settings",
            SimpleNamespace(enable_phone_detection=True),
        )
        client = test_context["client"]
        s_res = client.post(
            "/api/v1/sessions",
            json={"session_type": "EXAM"},
            headers={"Authorization": f"Bearer {test_context['learner_a_token']}"},
        )
        assert s_res.status_code == 201
        session_id = s_res.json()["data"]["session_id"]

        # MULTIPLE_FACES in EXAM -> AI_EXAM + MULTIPLE_FACES_DETECTED
        exam_res = client.post(
            f"/api/v1/sessions/{session_id}/events/draft",
            json=_draft_payload(
                session_id=session_id,
                event_id="evt-multi-001",
                event_type="MULTIPLE_FACES",
                source="webcam",
            ),
            headers={"Authorization": f"Bearer {test_context['ai_exam_token']}"},
        )
        assert exam_res.status_code == 201
        assert exam_res.json()["data"]["event_type"] == "MULTIPLE_FACES_DETECTED"
        assert exam_res.json()["data"]["source"] == "AI_EXAM"

        # PHONE_DETECTED in EXAM -> AI_EXAM + PHONE_DETECTED
        phone_res = client.post(
            f"/api/v1/sessions/{session_id}/events/draft",
            json=_draft_payload(
                session_id=session_id,
                event_id="evt-phone-001",
                event_type="PHONE_DETECTED",
                source="webcam",
            ),
            headers={"Authorization": f"Bearer {test_context['ai_exam_token']}"},
        )
        assert phone_res.status_code == 201
        assert phone_res.json()["data"]["event_type"] == "PHONE_DETECTED"
        assert phone_res.json()["data"]["source"] == "AI_EXAM"

        # TAB_HIDDEN from browser -> BROWSER + TAB_HIDDEN
        tab_res = client.post(
            f"/api/v1/sessions/{session_id}/events/draft",
            json=_draft_payload(
                session_id=session_id,
                event_id="evt-tab-001",
                event_type="TAB_HIDDEN",
                source="browser",
            ),
            headers={"Authorization": f"Bearer {test_context['learner_a_token']}"},
        )
        assert tab_res.status_code == 201
        assert tab_res.json()["data"]["event_type"] == "TAB_HIDDEN"
        assert tab_res.json()["data"]["source"] == "BROWSER"

    def test_draft_head_nod_adapts_to_learning_event(self, test_context):
        client = test_context["client"]
        s_res = client.post(
            "/api/v1/sessions",
            json={"session_type": "LEARNING"},
            headers={"Authorization": f"Bearer {test_context['learner_a_token']}"},
        )
        session_id = s_res.json()["data"]["session_id"]

        response = client.post(
            f"/api/v1/sessions/{session_id}/events/draft",
            json=_draft_payload(
                session_id=session_id,
                event_id="evt-nod-001",
                event_type="HEAD_NOD",
                source="webcam",
            ),
            headers={"Authorization": f"Bearer {test_context['ai_learning_token']}"},
        )
        assert response.status_code == 201
        assert response.json()["data"]["event_type"] == "HEAD_NOD_DETECTED"
        assert response.json()["data"]["source"] == "AI_LEARNING"

    def test_draft_rejects_mismatched_uuid_session_id(self, test_context):
        client = test_context["client"]
        s_res = client.post(
            "/api/v1/sessions",
            json={"session_type": "LEARNING"},
            headers={"Authorization": f"Bearer {test_context['learner_a_token']}"},
        )
        session_id = s_res.json()["data"]["session_id"]
        other_uuid = "00000000-0000-0000-0000-000000000999"

        res = client.post(
            f"/api/v1/sessions/{session_id}/events/draft",
            json=_draft_payload(session_id=other_uuid, event_id="evt-bad-sess"),
            headers={"Authorization": f"Bearer {test_context['ai_learning_token']}"},
        )
        assert res.status_code == 400

    def test_draft_inapplicable_rule_returns_422_or_204_when_ignored(self, test_context):
        client = test_context["client"]
        s_res = client.post(
            "/api/v1/sessions",
            json={"session_type": "LEARNING"},
            headers={"Authorization": f"Bearer {test_context['learner_a_token']}"},
        )
        session_id = s_res.json()["data"]["session_id"]
        multi_payload = _draft_payload(
            session_id=session_id,
            event_id="evt-multi-in-learning",
            event_type="MULTIPLE_FACES",
        )

        res_strict = client.post(
            f"/api/v1/sessions/{session_id}/events/draft",
            json=multi_payload,
            headers={"Authorization": f"Bearer {test_context['ai_learning_token']}"},
        )
        assert res_strict.status_code == 422

        res_ignored = client.post(
            f"/api/v1/sessions/{session_id}/events/draft?ignore_inapplicable=true",
            json=multi_payload,
            headers={"Authorization": f"Bearer {test_context['ai_learning_token']}"},
        )
        assert res_ignored.status_code == 204
