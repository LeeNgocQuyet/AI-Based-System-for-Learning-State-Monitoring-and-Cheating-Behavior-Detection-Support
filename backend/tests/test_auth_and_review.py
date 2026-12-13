from __future__ import annotations

from datetime import datetime, timezone
from uuid import uuid4

from app.models import InstructorSessionAccess


class TestAuthRegisterAndLogin:
    def test_register_creates_learner_and_normalizes_email(self, test_context):
        client = test_context["client"]
        res = client.post(
            "/api/v1/auth/register",
            json={
                "full_name": "  Nguyễn Văn Phúc  ",
                "email": "  New.Learner@Example.EDU ",
                "password": "StrongPassword123!",
            },
        )
        assert res.status_code == 201
        data = res.json()["data"]
        assert data["email"] == "new.learner@example.edu"
        assert data["full_name"] == "Nguyễn Văn Phúc"
        assert data["role"] == "LEARNER"
        assert data["status"] == "ACTIVE"

    def test_register_rejects_role_field_with_422(self, test_context):
        client = test_context["client"]
        res = client.post(
            "/api/v1/auth/register",
            json={
                "full_name": "Attacker",
                "email": "attacker@example.edu",
                "password": "StrongPassword123!",
                "role": "INSTRUCTOR",
            },
        )
        assert res.status_code == 422

    def test_register_duplicate_email_returns_409(self, test_context):
        client = test_context["client"]
        res = client.post(
            "/api/v1/auth/register",
            json={
                "full_name": "Duplicate",
                "email": "learner.a@example.edu",
                "password": "StrongPassword123!",
            },
        )
        assert res.status_code == 409

    def test_login_me_refresh_and_logout_flow(self, test_context):
        client = test_context["client"]

        # Wrong password returns generic 401
        bad = client.post(
            "/api/v1/auth/login",
            json={"email": "learner.a@example.edu", "password": "WrongPassword!"},
        )
        assert bad.status_code == 401
        assert bad.json()["detail"] == "Thông tin đăng nhập chưa đúng."

        # Valid login issues access token + HttpOnly refresh cookie
        ok = client.post(
            "/api/v1/auth/login",
            json={"email": "LEARNER.A@example.edu", "password": "Unused-Test-Password1!"},
        )
        assert ok.status_code == 200
        body = ok.json()
        assert body["token_type"] == "bearer"
        assert body["user"]["email"] == "learner.a@example.edu"
        assert body["user"]["role"] == "LEARNER"
        first_refresh_cookie = ok.cookies.get("refresh_token")
        assert first_refresh_cookie

        # /auth/me works with access token
        me = client.get(
            "/api/v1/auth/me",
            headers={"Authorization": f"Bearer {body['access_token']}"},
        )
        assert me.status_code == 200
        assert me.json()["data"]["email"] == "learner.a@example.edu"

        # /auth/me rejects service token with 403
        svc_me = client.get(
            "/api/v1/auth/me",
            headers={"Authorization": f"Bearer {test_context['ai_learning_token']}"},
        )
        assert svc_me.status_code == 403

        # Refresh rotates token
        refreshed = client.post("/api/v1/auth/refresh")
        assert refreshed.status_code == 200
        second_refresh_cookie = refreshed.cookies.get("refresh_token")
        assert second_refresh_cookie
        assert second_refresh_cookie != first_refresh_cookie

        # Reusing rotated-out refresh token fails
        reuse = client.post(
            "/api/v1/auth/refresh",
            cookies={"refresh_token": first_refresh_cookie},
        )
        assert reuse.status_code == 401

        # Logout revokes current refresh token and clears cookie
        out = client.post(
            "/api/v1/auth/logout",
            headers={"Authorization": f"Bearer {refreshed.json()['access_token']}"},
        )
        assert out.status_code == 200
        assert out.json() == {"status": "ok"}

        after_logout = client.post(
            "/api/v1/auth/refresh",
            cookies={"refresh_token": second_refresh_cookie},
        )
        assert after_logout.status_code == 401


class TestEventReview:
    def _create_session_with_event(self, test_context):
        client = test_context["client"]
        s_res = client.post(
            "/api/v1/sessions",
            json={"session_type": "LEARNING"},
            headers={"Authorization": f"Bearer {test_context['learner_a_token']}"},
        )
        assert s_res.status_code == 201
        session_id = s_res.json()["data"]["session_id"]

        event_id = str(uuid4())
        e_res = client.post(
            f"/api/v1/sessions/{session_id}/events",
            json={
                "event_id": event_id,
                "schema_version": "1.0.0",
                "session_id": session_id,
                "event_type": "EYES_CLOSED_LONG",
                "occurred_at": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
                "source": "AI_LEARNING",
                "duration_ms": 2500,
                "confidence": 0.92,
                "metadata": {},
            },
            headers={"Authorization": f"Bearer {test_context['ai_learning_token']}"},
        )
        assert e_res.status_code == 201
        return session_id, event_id

    def test_instructor_with_grant_can_review_and_unreview_event(self, test_context):
        client = test_context["client"]
        db = test_context["db"]
        instructor = test_context["instructor"]
        session_id, event_id = self._create_session_with_event(test_context)

        # Without grant -> 404
        no_grant = client.patch(
            f"/api/v1/sessions/{session_id}/events/{event_id}/review",
            json={"is_reviewed": True},
            headers={"Authorization": f"Bearer {test_context['instructor_token']}"},
        )
        assert no_grant.status_code == 404

        # Grant instructor access
        from uuid import UUID
        db.add(InstructorSessionAccess(instructor_id=instructor.user_id, session_id=UUID(session_id)))
        db.commit()

        # Learner cannot review -> 403
        learner_attempt = client.patch(
            f"/api/v1/sessions/{session_id}/events/{event_id}/review",
            json={"is_reviewed": True},
            headers={"Authorization": f"Bearer {test_context['learner_a_token']}"},
        )
        assert learner_attempt.status_code == 403

        # Instructor marks reviewed -> 200
        reviewed = client.patch(
            f"/api/v1/sessions/{session_id}/events/{event_id}/review",
            json={"is_reviewed": True},
            headers={"Authorization": f"Bearer {test_context['instructor_token']}"},
        )
        assert reviewed.status_code == 200
        assert reviewed.json()["data"]["is_reviewed"] is True
        assert reviewed.json()["data"]["reviewed_at"] is not None

        # Report reflects reviewed_count == 1
        report = client.get(
            f"/api/v1/sessions/{session_id}/report",
            headers={"Authorization": f"Bearer {test_context['instructor_token']}"},
        )
        assert report.status_code == 200
        assert report.json()["data"]["reviewed_count"] == 1

        # Unreview -> reviewed_at cleared
        unreviewed = client.patch(
            f"/api/v1/sessions/{session_id}/events/{event_id}/review",
            json={"is_reviewed": False},
            headers={"Authorization": f"Bearer {test_context['instructor_token']}"},
        )
        assert unreviewed.status_code == 200
        assert unreviewed.json()["data"]["is_reviewed"] is False
        assert unreviewed.json()["data"]["reviewed_at"] is None
