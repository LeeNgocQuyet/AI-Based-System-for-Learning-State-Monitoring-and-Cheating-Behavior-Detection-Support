from __future__ import annotations

from datetime import datetime, timezone
from threading import Lock
from typing import Any

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

router = APIRouter(prefix="/class-sessions", tags=["ClassSessions"])

_LOCK = Lock()
_CLASS_SESSIONS: dict[str, dict[str, Any]] = {}


class ClassSessionCreateIn(BaseModel):
    id: str = Field(..., min_length=1, max_length=120)
    course_id: str = Field(..., min_length=1, max_length=64)
    type: str = Field(default="Phiên học", max_length=64)
    title: str = Field(..., min_length=1, max_length=255)
    duration: int = Field(default=90, ge=1, le=600)
    status: str = Field(default="Đang diễn ra", max_length=64)
    started_at: str | None = None
    started_label: str = Field(default="Vừa bắt đầu", max_length=64)
    teacher_name: str | None = Field(default=None, max_length=120)


class ClassSessionJoinIn(BaseModel):
    student_id: str = Field(..., min_length=1, max_length=120)
    student_name: str = Field(..., min_length=1, max_length=255)
    status: str = Field(default="stable", max_length=64)


@router.get("", summary="List active and recent demo class sessions")
def list_class_sessions():
    with _LOCK:
        items = list(_CLASS_SESSIONS.values())
    items.sort(key=lambda item: item.get("started_at", ""), reverse=True)
    return {"data": items}


@router.post("", summary="Publish or update a teacher-opened class session")
def upsert_class_session(payload: ClassSessionCreateIn):
    now_iso = datetime.now(timezone.utc).isoformat()
    with _LOCK:
        existing = _CLASS_SESSIONS.get(payload.id)
        record = {
            "id": payload.id,
            "courseId": payload.course_id,
            "type": payload.type,
            "title": payload.title,
            "duration": payload.duration,
            "status": payload.status,
            "startedAt": payload.started_at or now_iso,
            "startedLabel": payload.started_label,
            "teacherName": payload.teacher_name,
            "participants": existing.get("participants", []) if existing else [],
            "events": existing.get("events", []) if existing else [],
            "attendanceSeeded": existing.get("attendanceSeeded", False) if existing else False,
        }
        _CLASS_SESSIONS[payload.id] = record
    return {"data": record}


@router.post("/{session_id}/join", summary="Record a student joining an active class session")
def join_class_session(session_id: str, payload: ClassSessionJoinIn):
    now_iso = datetime.now(timezone.utc).isoformat()
    with _LOCK:
        session = _CLASS_SESSIONS.get(session_id)
        if session is None:
            raise HTTPException(status_code=404, detail="Class session not found")
        participants = [
            p for p in session.get("participants", [])
            if p.get("studentId") != payload.student_id
        ]
        participants.append({
            "studentId": payload.student_id,
            "studentName": payload.student_name,
            "sessionId": session_id,
            "status": payload.status,
            "joinedAt": now_iso,
            "events": [],
        })
        session["participants"] = participants
    return {"data": session}


@router.post("/{session_id}/end", summary="End a teacher-opened class session")
def end_class_session(session_id: str):
    with _LOCK:
        session = _CLASS_SESSIONS.get(session_id)
        if session is None:
            raise HTTPException(status_code=404, detail="Class session not found")
        session["status"] = "Đã kết thúc"
    return {"data": session}
