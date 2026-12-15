from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path
from typing import Annotated
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, HTTPException, UploadFile, status
from fastapi.responses import FileResponse
from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.dependencies import get_principal, require_learner
from app.core.security import ServicePrincipal
from app.db.session import get_db
from app.models import Event, EventEvidence, LearningSession, User
from app.models.enums import EventType, SessionStatus
from app.schemas.evidence import EventEvidenceOut, EventEvidenceResponse
from app.services.session_service import as_utc, get_accessible_session

router = APIRouter(prefix="/sessions/{session_id}", tags=["Evidence"])

CAPTURE_EVENT_TYPES = {
    EventType.EYES_CLOSED_LONG,
    EventType.YAWN_DETECTED,
    EventType.HEAD_NOD_DETECTED,
    EventType.LOOK_AWAY_DETECTED,
    EventType.FACE_NOT_DETECTED,
    EventType.MULTIPLE_FACES_DETECTED,
    EventType.PHONE_DETECTED,
    EventType.TAB_HIDDEN,
}


def _evidence_out(entity: EventEvidence) -> EventEvidenceOut:
    return EventEvidenceOut(
        evidence_id=entity.evidence_id,
        event_id=entity.event_id,
        session_id=entity.session_id,
        mime_type=entity.mime_type,
        size_bytes=entity.size_bytes,
        captured_at=as_utc(entity.captured_at),
        download_url=f"/api/v1/sessions/{entity.session_id}/evidence/{entity.evidence_id}",
    )


@router.post(
    "/events/{event_id}/evidence",
    response_model=EventEvidenceResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Upload one webcam evidence image for a detected event",
)
async def upload_event_evidence(
    session_id: UUID,
    event_id: UUID,
    file: UploadFile,
    learner: Annotated[User, Depends(require_learner)],
    db: Annotated[Session, Depends(get_db)],
):
    session = db.get(LearningSession, session_id)
    if session is None or session.learner_id != learner.user_id:
        raise HTTPException(status_code=404, detail="Session not found")
    if session.status != SessionStatus.ACTIVE:
        raise HTTPException(status_code=409, detail="Evidence can only be uploaded for an active session")

    event = db.get(Event, event_id)
    if event is None or event.session_id != session_id or event.event_type not in CAPTURE_EVENT_TYPES:
        raise HTTPException(status_code=404, detail="Event not found")
    existing = db.scalar(select(EventEvidence).where(EventEvidence.event_id == event_id))
    if existing is not None:
        raise HTTPException(status_code=409, detail="Evidence already exists for this event")

    if file.content_type != "image/jpeg":
        raise HTTPException(status_code=415, detail="Evidence must be a JPEG image")

    content = await file.read(settings.evidence_max_bytes + 1)
    if not content:
        raise HTTPException(status_code=400, detail="Evidence file is empty")
    if len(content) > settings.evidence_max_bytes:
        raise HTTPException(status_code=413, detail="Evidence image exceeds the configured size limit")
    if not content.startswith(b"\xff\xd8") or not content.endswith(b"\xff\xd9"):
        raise HTTPException(status_code=415, detail="Evidence must be a valid JPEG image")

    evidence_id = uuid4()
    evidence_dir = settings.evidence_dir / str(session_id)
    evidence_dir.mkdir(parents=True, exist_ok=True)
    storage_path = evidence_dir / f"{evidence_id}.jpg"
    try:
        storage_path.write_bytes(content)
        entity = EventEvidence(
            evidence_id=evidence_id,
            session_id=session_id,
            event_id=event_id,
            storage_path=str(storage_path),
            mime_type="image/jpeg",
            size_bytes=len(content),
            captured_at=datetime.now(timezone.utc),
        )
        db.add(entity)
        metadata = dict(event.metadata_json or {})
        metadata["evidence"] = {
            "evidence_id": str(evidence_id),
            "captured_at": entity.captured_at.isoformat().replace("+00:00", "Z"),
            "mime_type": "image/jpeg",
        }
        event.metadata_json = metadata
        db.commit()
        db.refresh(entity)
    except (OSError, SQLAlchemyError):
        db.rollback()
        storage_path.unlink(missing_ok=True)
        raise

    return {"data": _evidence_out(entity)}


@router.get("/evidence/{evidence_id}", summary="Download an evidence image within caller access scope")
def get_event_evidence(
    session_id: UUID,
    evidence_id: UUID,
    principal: Annotated[User | ServicePrincipal, Depends(get_principal)],
    db: Annotated[Session, Depends(get_db)],
):
    get_accessible_session(db, session_id, principal)
    entity = db.get(EventEvidence, evidence_id)
    if entity is None or entity.session_id != session_id:
        raise HTTPException(status_code=404, detail="Evidence not found")

    path = Path(entity.storage_path)
    if not path.is_file():
        raise HTTPException(status_code=404, detail="Evidence file unavailable")
    return FileResponse(path, media_type=entity.mime_type, filename=f"{evidence_id}.jpg")
