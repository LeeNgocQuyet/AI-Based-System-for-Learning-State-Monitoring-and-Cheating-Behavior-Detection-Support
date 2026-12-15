from __future__ import annotations

import json
import os
from datetime import datetime, timezone
from pathlib import Path
from threading import Lock
from typing import Annotated, Any
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.dependencies import require_instructor, require_learner, require_user
from app.db.session import get_db
from app.models import InstructorSessionAccess, LearningSession, User
from app.models.enums import AccountStatus, SessionStatus, UserRole
from app.realtime.manager import connection_manager
from app.services.session_service import update_session_status

router = APIRouter(prefix="/class-sessions", tags=["ClassSessions"])

_LOCK = Lock()
_CLASS_SESSIONS: dict[str, dict[str, Any]] = {}
_LOADED = False
_STORE_PATH = Path(__file__).resolve().parents[3] / "data" / "class_sessions.json"


def _is_test_env() -> bool:
    return bool(os.getenv("PYTEST_CURRENT_TEST"))


def _ensure_loaded_locked() -> None:
    global _LOADED
    if _LOADED:
        return
    _LOADED = True
    if _is_test_env() or not _STORE_PATH.is_file():
        return
    try:
        raw = json.loads(_STORE_PATH.read_text(encoding="utf-8"))
        if isinstance(raw, dict):
            _CLASS_SESSIONS.update(raw)
    except (OSError, json.JSONDecodeError):
        pass


def _persist_locked() -> None:
    if _is_test_env():
        return
    try:
        _STORE_PATH.parent.mkdir(parents=True, exist_ok=True)
        _STORE_PATH.write_text(
            json.dumps(_CLASS_SESSIONS, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
    except OSError:
        pass


def reset_class_sessions() -> None:
    global _LOADED
    with _LOCK:
        _CLASS_SESSIONS.clear()
        _LOADED = True


def is_linked_to_class_session(learning_session_id: UUID | str) -> bool:
    target = str(learning_session_id)
    with _LOCK:
        _ensure_loaded_locked()
        return any(
            target in (item.get("linkedSessionIds") or [])
            for item in _CLASS_SESSIONS.values()
        )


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
    backend_session_id: UUID | None = None


class ClassSessionLeaveIn(BaseModel):
    student_id: str = Field(..., min_length=1, max_length=120)


@router.get("", summary="List active and recent class sessions")
def list_class_sessions(_user: Annotated[User, Depends(require_user)]):
    with _LOCK:
        _ensure_loaded_locked()
        items = list(_CLASS_SESSIONS.values())
    items.sort(key=lambda item: item.get("startedAt", ""), reverse=True)
    return {"data": items}


@router.post("", summary="Publish or update a teacher-opened class session")
def upsert_class_session(
    payload: ClassSessionCreateIn,
    instructor: Annotated[User, Depends(require_instructor)],
):
    now_iso = datetime.now(timezone.utc).isoformat()
    with _LOCK:
        _ensure_loaded_locked()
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
            "teacherName": payload.teacher_name or instructor.full_name,
            "teacherId": str(instructor.user_id),
            "participants": existing.get("participants", []) if existing else [],
            "events": existing.get("events", []) if existing else [],
            "attendanceSeeded": existing.get("attendanceSeeded", False) if existing else False,
            "linkedSessionIds": existing.get("linkedSessionIds", []) if existing else [],
        }
        _CLASS_SESSIONS[payload.id] = record
        _persist_locked()
    return {"data": record}


@router.post("/{session_id}/join", summary="Record a learner joining an active class session")
def join_class_session(
    session_id: str,
    payload: ClassSessionJoinIn,
    learner: Annotated[User, Depends(require_learner)],
    db: Annotated[Session, Depends(get_db)],
):
    now_iso = datetime.now(timezone.utc).isoformat()
    with _LOCK:
        _ensure_loaded_locked()
        session = _CLASS_SESSIONS.get(session_id)
        if session is None:
            raise HTTPException(status_code=404, detail="Class session not found")
        if session.get("status") != "Đang diễn ra":
            raise HTTPException(status_code=409, detail="Phiên đã kết thúc, không thể tham gia.")

        participants = [
            p for p in session.get("participants", [])
            if p.get("studentId") != payload.student_id
        ]
        participants.append({
            "studentId": payload.student_id,
            "studentName": payload.student_name or learner.full_name,
            "learnerUserId": str(learner.user_id),
            "sessionId": session_id,
            "backendSessionId": str(payload.backend_session_id) if payload.backend_session_id else None,
            "status": payload.status,
            "joinedAt": now_iso,
            "leftAt": None,
            "events": [],
        })
        session["participants"] = participants

        linked = list(session.get("linkedSessionIds") or [])
        if payload.backend_session_id is not None:
            bsid = str(payload.backend_session_id)
            if bsid not in linked:
                linked.append(bsid)
        session["linkedSessionIds"] = linked
        _persist_locked()

    if payload.backend_session_id is not None:
        entity = db.get(LearningSession, payload.backend_session_id)
        if entity is not None and entity.learner_id == learner.user_id:
            instructor_ids = db.scalars(
                select(User.user_id).where(
                    User.role == UserRole.INSTRUCTOR,
                    User.status == AccountStatus.ACTIVE,
                )
            ).all()
            added = False
            for instructor_id in instructor_ids:
                if db.get(InstructorSessionAccess, (instructor_id, entity.session_id)) is None:
                    db.add(InstructorSessionAccess(instructor_id=instructor_id, session_id=entity.session_id))
                    added = True
            if added:
                db.commit()

    return {"data": session}


@router.post("/{session_id}/leave", summary="Record a learner leaving without ending the class session")
def leave_class_session(
    session_id: str,
    payload: ClassSessionLeaveIn,
    _learner: Annotated[User, Depends(require_learner)],
):
    now_iso = datetime.now(timezone.utc).isoformat()
    with _LOCK:
        _ensure_loaded_locked()
        session = _CLASS_SESSIONS.get(session_id)
        if session is None:
            raise HTTPException(status_code=404, detail="Class session not found")
        for p in session.get("participants", []):
            if p.get("studentId") == payload.student_id:
                p["status"] = "left"
                p["leftAt"] = now_iso
        _persist_locked()
    return {"data": session}


@router.post("/{session_id}/end", summary="End a class session and all linked learner sessions (instructor only)")
async def end_class_session(
    session_id: str,
    instructor: Annotated[User, Depends(require_instructor)],
    db: Annotated[Session, Depends(get_db)],
):
    with _LOCK:
        _ensure_loaded_locked()
        session = _CLASS_SESSIONS.get(session_id)
        if session is None:
            raise HTTPException(status_code=404, detail="Class session not found")
        session["status"] = "Đã kết thúc"
        session["endedAt"] = datetime.now(timezone.utc).isoformat()
        session["endedBy"] = instructor.full_name
        linked_ids = list(session.get("linkedSessionIds") or [])
        _persist_locked()

    for raw_sid in linked_ids:
        try:
            sid = UUID(raw_sid)
        except ValueError:
            continue
        entity = db.get(LearningSession, sid)
        if entity is not None and entity.status != SessionStatus.ENDED:
            update_session_status(db, entity, SessionStatus.ENDED)
        ended_payload = {
            "type": "session.ended",
            "session_id": str(sid),
            "class_session_id": session_id,
            "ended_by": "INSTRUCTOR",
            "status": "ENDED",
        }
        await connection_manager.broadcast_session(sid, ended_payload)
        instructor_ids = set(
            db.scalars(
                select(InstructorSessionAccess.instructor_id).where(
                    InstructorSessionAccess.session_id == sid
                )
            ).all()
        )
        await connection_manager.broadcast_teachers(instructor_ids, ended_payload)

    return {"data": session}
