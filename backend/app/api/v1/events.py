from __future__ import annotations

from datetime import datetime
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from sqlalchemy.orm import Session

from app.core.dependencies import get_principal, require_instructor
from app.core.security import ServicePrincipal
from app.db.session import get_db
from app.models import Event, LearningSession, User
from app.models.enums import EventSource, EventType, Severity
from app.schemas.contract_adapter import (
    DraftEventPayload,
    adapt_draft_event_to_v1,
    is_draft_event_applicable,
)
from app.schemas.event import EventIngest, EventListOut, EventOut, EventResponse, EventReviewUpdate
from app.services.alert_service import publish_event
from app.services.event_service import ingest_event, list_session_events, review_event
from app.services.session_service import as_utc

router = APIRouter(prefix="/sessions/{session_id}/events", tags=["Events"])


def to_event_out(entity: Event) -> EventOut:
    return EventOut(
        event_id=entity.event_id,
        schema_version=entity.schema_version,
        session_id=entity.session_id,
        event_type=entity.event_type.value,
        occurred_at=as_utc(entity.occurred_at),
        received_at=as_utc(entity.received_at),
        source=entity.source.value,
        severity=entity.severity.value,
        duration_ms=entity.duration_ms,
        confidence=float(entity.confidence) if entity.confidence is not None else None,
        message=entity.message,
        is_reviewed=bool(getattr(entity, "is_reviewed", False)),
        reviewed_at=as_utc(getattr(entity, "reviewed_at", None)),
        metadata=entity.metadata_json or {},
    )


@router.post(
    "",
    response_model=EventResponse,
    status_code=status.HTTP_201_CREATED,
    responses={200: {"model": EventResponse, "description": "Exact idempotent retry; existing event returned"}},
    summary="Ingest one event",
)
async def post_event(
    session_id: UUID,
    payload: EventIngest,
    response: Response,
    principal: Annotated[User | ServicePrincipal, Depends(get_principal)],
    db: Annotated[Session, Depends(get_db)],
):
    entity, duplicate = ingest_event(db, session_id, payload, principal)
    if duplicate:
        response.status_code = status.HTTP_200_OK
    else:
        # ingest_event commits to PostgreSQL before publishing to live clients.
        # Cooldown affects alert.triggered only; event.created is never suppressed.
        await publish_event(
            db=db,
            event=entity,
            event_payload=to_event_out(entity).model_dump(mode="json"),
        )
    return {"data": to_event_out(entity)}


@router.post(
    "/draft",
    response_model=EventResponse,
    status_code=status.HTTP_201_CREATED,
    responses={
        200: {"model": EventResponse, "description": "Exact idempotent retry; existing event returned"},
        204: {"description": "Inapplicable draft rule skipped when ignore_inapplicable=true"},
    },
    summary="Ingest one 0.1.0-draft event from event-engine via v1 adapter",
)
async def post_draft_event(
    session_id: UUID,
    payload: DraftEventPayload,
    response: Response,
    principal: Annotated[User | ServicePrincipal, Depends(get_principal)],
    db: Annotated[Session, Depends(get_db)],
    ignore_inapplicable: bool = Query(
        default=False,
        description="Return 204 No Content instead of 422 when a draft rule does not apply to this session_type",
    ),
):
    session = db.get(LearningSession, session_id)
    if session is None:
        raise HTTPException(status_code=404, detail="Session not found")

    if ignore_inapplicable and not is_draft_event_applicable(
        payload.event_type, payload.source, session.session_type
    ):
        return Response(status_code=status.HTTP_204_NO_CONTENT)

    adapted = adapt_draft_event_to_v1(payload, session_id=session_id, session_type=session.session_type)
    entity, duplicate = ingest_event(db, session_id, adapted, principal)
    if duplicate:
        response.status_code = status.HTTP_200_OK
    else:
        await publish_event(
            db=db,
            event=entity,
            event_payload=to_event_out(entity).model_dump(mode="json"),
        )
    return {"data": to_event_out(entity)}


@router.get("", response_model=EventListOut, summary="List events of an accessible session")
def get_events(
    session_id: UUID,
    principal: Annotated[User | ServicePrincipal, Depends(get_principal)],
    db: Annotated[Session, Depends(get_db)],
    event_type: EventType | None = None,
    severity: Severity | None = None,
    source: EventSource | None = None,
    from_dt: datetime | None = Query(default=None, alias="from"),
    to_dt: datetime | None = Query(default=None, alias="to"),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
):
    if from_dt and to_dt and from_dt >= to_dt:
        from fastapi import HTTPException
        raise HTTPException(status_code=422, detail="from must be earlier than to")
    items, total = list_session_events(
        db, session_id, principal, event_type, severity, source,
        from_dt, to_dt, page, page_size,
    )
    return {"data": [to_event_out(item) for item in items], "page": page, "page_size": page_size, "total": total}


@router.patch(
    "/{event_id}/review",
    response_model=EventResponse,
    summary="Mark or unmark an event as reviewed (instructor only)",
)
def patch_event_review(
    session_id: UUID,
    event_id: UUID,
    payload: EventReviewUpdate,
    instructor: Annotated[User, Depends(require_instructor)],
    db: Annotated[Session, Depends(get_db)],
):
    entity = review_event(db, session_id, event_id, instructor, is_reviewed=payload.is_reviewed)
    return {"data": to_event_out(entity)}
