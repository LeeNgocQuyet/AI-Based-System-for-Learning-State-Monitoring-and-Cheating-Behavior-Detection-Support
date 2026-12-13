from __future__ import annotations

from contextlib import contextmanager
import logging
from uuid import UUID

from fastapi import APIRouter, HTTPException, Query, WebSocket, WebSocketDisconnect
from fastapi.security import HTTPAuthorizationCredentials
from sqlalchemy.orm import Session

from app.core.dependencies import get_db, get_principal
from app.core.security import ServicePrincipal
from app.models import User
from app.models.enums import UserRole
from app.realtime.manager import connection_manager
from app.services.session_service import get_accessible_session

router = APIRouter(tags=["Realtime WebSocket"])
logger = logging.getLogger(__name__)


@contextmanager
def _open_handshake_db(websocket: WebSocket):
    """Open a short-lived DB session strictly for the WebSocket handshake.

    Respects FastAPI dependency_overrides (used in pytest) while ensuring the
    underlying SQLAlchemy connection is returned to the pool before the long-lived
    WebSocket receive loop begins.
    """
    provider = websocket.app.dependency_overrides.get(get_db, get_db)
    gen = provider()
    db: Session = next(gen)
    try:
        yield db
    finally:
        db.rollback()
        try:
            next(gen)
        except StopIteration:
            pass


def _principal_from_query_token(token: str, db: Session) -> User | ServicePrincipal:
    """Reuse the same JWT validation and account-status checks as REST APIs."""
    credentials = HTTPAuthorizationCredentials(scheme="Bearer", credentials=token)
    return get_principal(credentials=credentials, db=db)


@router.websocket("/ws/sessions/{session_id}")
async def learner_session_stream(
    websocket: WebSocket,
    session_id: UUID,
    token: str | None = Query(default=None, description="Short-lived learner access token for the MVP WebSocket handshake"),
):
    if not token:
        await websocket.close(code=1008, reason="Authentication required")
        logger.warning("websocket.rejected channel=session session_id=%s reason=missing_token", session_id)
        return

    with _open_handshake_db(websocket) as db:
        try:
            principal = _principal_from_query_token(token, db)
        except HTTPException:
            await websocket.close(code=1008, reason="Invalid or expired token")
            logger.warning("websocket.rejected channel=session session_id=%s reason=invalid_token", session_id)
            return

        if not isinstance(principal, User) or principal.role != UserRole.LEARNER:
            await websocket.close(code=1008, reason="Learner role required")
            logger.warning("websocket.rejected channel=session session_id=%s reason=role_denied", session_id)
            return

        try:
            get_accessible_session(db, session_id, principal)
        except HTTPException:
            await websocket.close(code=1008, reason="Session is not accessible")
            logger.warning(
                "websocket.rejected channel=session session_id=%s user_id=%s reason=scope_denied",
                session_id,
                principal.user_id,
            )
            return
        user_id = principal.user_id

    await websocket.accept()
    connection_manager.connect_session(session_id, websocket)
    logger.info("websocket.connected channel=session session_id=%s user_id=%s", session_id, user_id)
    await websocket.send_json({
        "type": "connection.ready",
        "channel": "session",
        "session_id": str(session_id),
        "replay_available": False,
    })

    try:
        while True:
            incoming = await websocket.receive_text()
            if incoming.strip().lower() == "ping":
                await websocket.send_json({"type": "pong"})
    except WebSocketDisconnect:
        logger.info("websocket.disconnected channel=session session_id=%s user_id=%s", session_id, user_id)
    finally:
        connection_manager.disconnect_session(session_id, websocket)


@router.websocket("/ws/teacher/live")
async def instructor_live_stream(
    websocket: WebSocket,
    token: str | None = Query(default=None, description="Short-lived instructor access token for the MVP WebSocket handshake"),
):
    if not token:
        await websocket.close(code=1008, reason="Authentication required")
        logger.warning("websocket.rejected channel=teacher reason=missing_token")
        return

    with _open_handshake_db(websocket) as db:
        try:
            principal = _principal_from_query_token(token, db)
        except HTTPException:
            await websocket.close(code=1008, reason="Invalid or expired token")
            logger.warning("websocket.rejected channel=teacher reason=invalid_token")
            return

        if not isinstance(principal, User) or principal.role != UserRole.INSTRUCTOR:
            await websocket.close(code=1008, reason="Instructor role required")
            logger.warning("websocket.rejected channel=teacher reason=role_denied")
            return
        instructor_id = principal.user_id

    await websocket.accept()
    connection_manager.connect_teacher(instructor_id, websocket)
    logger.info("websocket.connected channel=teacher user_id=%s", instructor_id)
    await websocket.send_json({
        "type": "connection.ready",
        "channel": "teacher",
        "instructor_id": str(instructor_id),
        "replay_available": False,
    })

    try:
        while True:
            incoming = await websocket.receive_text()
            if incoming.strip().lower() == "ping":
                await websocket.send_json({"type": "pong"})
    except WebSocketDisconnect:
        logger.info("websocket.disconnected channel=teacher user_id=%s", instructor_id)
    finally:
        connection_manager.disconnect_teacher(instructor_id, websocket)
