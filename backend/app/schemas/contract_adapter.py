from __future__ import annotations

from datetime import datetime, timezone
from enum import Enum
from typing import Any
from uuid import NAMESPACE_URL, UUID, uuid5

from fastapi import HTTPException
from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.models.enums import SessionType
from app.schemas.event import EventIngest, EventSourceValue, EventTypeValue


class DraftEventType(str, Enum):
    EYES_CLOSED = "EYES_CLOSED"
    MOUTH_OPEN = "MOUTH_OPEN"
    HEAD_TURNED = "HEAD_TURNED"
    HEAD_NOD = "HEAD_NOD"
    FACE_NOT_DETECTED = "FACE_NOT_DETECTED"
    MULTIPLE_FACES = "MULTIPLE_FACES"
    PHONE_DETECTED = "PHONE_DETECTED"
    TAB_HIDDEN = "TAB_HIDDEN"


class DraftEventSource(str, Enum):
    WEBCAM = "webcam"
    VIDEO = "video"
    BROWSER = "browser"


class DraftEvidence(BaseModel):
    model_config = ConfigDict(extra="forbid")

    first_sequence: int = Field(ge=0)
    last_sequence: int = Field(ge=0)
    phone_confidence: float | None = Field(default=None, ge=0, le=1)


class DraftEventPayload(BaseModel):
    """Schema matching shared/schemas/event.schema.json (0.1.0-draft) emitted by event-engine."""

    model_config = ConfigDict(extra="forbid")

    schema_version: str = Field(pattern=r"^0\.1\.0-draft$")
    schema_status: str = Field(pattern=r"^DRAFT$")
    is_synthetic: bool
    session_id: str = Field(min_length=1)
    source_id: str = Field(min_length=1)
    timestamp: datetime
    source: DraftEventSource
    event_id: str = Field(min_length=1)
    event_type: DraftEventType
    started_at: datetime
    ended_at: datetime
    start_offset_ms: int = Field(ge=0)
    end_offset_ms: int = Field(ge=0)
    duration_ms: int = Field(ge=0)
    severity: None = None
    evidence: DraftEvidence | None = None

    @field_validator("timestamp", "started_at", "ended_at")
    @classmethod
    def require_utc_timestamp(cls, value: datetime) -> datetime:
        if value.tzinfo is None or value.utcoffset() is None:
            raise ValueError("Timestamp must include a timezone and be UTC")
        if value.utcoffset().total_seconds() != 0:
            raise ValueError("Timestamp must be UTC (Z or +00:00)")
        return value.astimezone(timezone.utc)


DRAFT_TO_V1_EVENT_TYPE: dict[DraftEventType, EventTypeValue] = {
    DraftEventType.EYES_CLOSED: EventTypeValue.EYES_CLOSED_LONG,
    DraftEventType.MOUTH_OPEN: EventTypeValue.YAWN_DETECTED,
    DraftEventType.HEAD_TURNED: EventTypeValue.LOOK_AWAY_DETECTED,
    DraftEventType.HEAD_NOD: EventTypeValue.HEAD_NOD_DETECTED,
    DraftEventType.FACE_NOT_DETECTED: EventTypeValue.FACE_NOT_DETECTED,
    DraftEventType.MULTIPLE_FACES: EventTypeValue.MULTIPLE_FACES_DETECTED,
    DraftEventType.PHONE_DETECTED: EventTypeValue.PHONE_DETECTED,
    DraftEventType.TAB_HIDDEN: EventTypeValue.TAB_HIDDEN,
}


def _resolve_event_uuid(raw_event_id: str) -> UUID:
    try:
        return UUID(raw_event_id)
    except ValueError:
        return uuid5(NAMESPACE_URL, f"group3-draft-event:{raw_event_id}")


def is_draft_event_applicable(
    draft_event_type: DraftEventType,
    draft_source: DraftEventSource,
    session_type: SessionType,
) -> bool:
    """Check whether a 0.1.0-draft event applies to the target session_type."""
    if draft_event_type == DraftEventType.TAB_HIDDEN or draft_source == DraftEventSource.BROWSER:
        return True
    if draft_event_type in {
        DraftEventType.EYES_CLOSED,
        DraftEventType.MOUTH_OPEN,
        DraftEventType.HEAD_NOD,
    }:
        return session_type == SessionType.LEARNING
    if draft_event_type == DraftEventType.MULTIPLE_FACES:
        return session_type == SessionType.EXAM
    if draft_event_type == DraftEventType.PHONE_DETECTED:
        return session_type == SessionType.EXAM
    return True


def _resolve_v1_source(
    draft_event_type: DraftEventType,
    draft_source: DraftEventSource,
    session_type: SessionType,
) -> EventSourceValue:
    if draft_event_type == DraftEventType.TAB_HIDDEN or draft_source == DraftEventSource.BROWSER:
        return EventSourceValue.BROWSER
    if draft_event_type in {
        DraftEventType.EYES_CLOSED,
        DraftEventType.MOUTH_OPEN,
        DraftEventType.HEAD_NOD,
    }:
        if session_type != SessionType.LEARNING:
            raise HTTPException(
                status_code=422,
                detail=f"Draft event {draft_event_type.value} is only applicable to LEARNING sessions",
            )
        return EventSourceValue.AI_LEARNING
    if draft_event_type == DraftEventType.MULTIPLE_FACES:
        if session_type != SessionType.EXAM:
            raise HTTPException(
                status_code=422,
                detail="Draft event MULTIPLE_FACES is only applicable to EXAM sessions",
            )
        return EventSourceValue.AI_EXAM
    if draft_event_type == DraftEventType.PHONE_DETECTED:
        if session_type != SessionType.EXAM:
            raise HTTPException(
                status_code=422,
                detail="Draft event PHONE_DETECTED is only applicable to EXAM sessions",
            )
        return EventSourceValue.AI_EXAM
    # HEAD_TURNED and FACE_NOT_DETECTED are valid in both LEARNING and EXAM.
    return EventSourceValue.AI_EXAM if session_type == SessionType.EXAM else EventSourceValue.AI_LEARNING


def adapt_draft_event_to_v1(
    draft: DraftEventPayload,
    session_id: UUID,
    session_type: SessionType,
) -> EventIngest:
    """Convert a 0.1.0-draft event-engine payload into a canonical Backend 1.0.0 EventIngest."""
    try:
        parsed_body_session_id = UUID(draft.session_id)
    except ValueError:
        parsed_body_session_id = None

    if parsed_body_session_id is not None and parsed_body_session_id != session_id:
        raise HTTPException(status_code=400, detail="session_id in body must match path parameter")

    v1_event_type = DRAFT_TO_V1_EVENT_TYPE[draft.event_type]
    v1_source = _resolve_v1_source(draft.event_type, draft.source, session_type)

    metadata: dict[str, Any] = {
        "draft_schema_version": draft.schema_version,
        "draft_event_type": draft.event_type.value,
        "draft_event_id": draft.event_id,
        "draft_source": draft.source.value,
        "source_id": draft.source_id,
        "is_synthetic": draft.is_synthetic,
        "ended_at": draft.ended_at.isoformat().replace("+00:00", "Z"),
        "start_offset_ms": draft.start_offset_ms,
        "end_offset_ms": draft.end_offset_ms,
    }
    if parsed_body_session_id is None:
        metadata["draft_session_id"] = draft.session_id
    if draft.evidence is not None:
        metadata["evidence"] = draft.evidence.model_dump(exclude_none=True)

    return EventIngest(
        event_id=_resolve_event_uuid(draft.event_id),
        schema_version="1.0.0",
        session_id=session_id,
        event_type=v1_event_type,
        occurred_at=draft.started_at,
        source=v1_source,
        duration_ms=draft.duration_ms,
        confidence=None,
        metadata=metadata,
    )
