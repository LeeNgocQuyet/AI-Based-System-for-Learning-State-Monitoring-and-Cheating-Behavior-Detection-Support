from __future__ import annotations

from datetime import datetime
from uuid import UUID

from pydantic import BaseModel


class EventEvidenceOut(BaseModel):
    evidence_id: UUID
    event_id: UUID
    session_id: UUID
    mime_type: str
    size_bytes: int
    captured_at: datetime
    download_url: str


class EventEvidenceResponse(BaseModel):
    data: EventEvidenceOut
