from fastapi import APIRouter

from app.api.v1.auth import router as auth_router
from app.api.v1.class_sessions import router as class_sessions_router
from app.api.v1.events import router as events_router
from app.api.v1.sessions import router as sessions_router
from app.api.v1.teacher import router as teacher_router
from app.api.v1.websocket import router as websocket_router
from app.api.v1.evidence import router as evidence_router

api_router = APIRouter()
api_router.include_router(auth_router)
api_router.include_router(class_sessions_router)
api_router.include_router(sessions_router)
api_router.include_router(events_router)
api_router.include_router(teacher_router)
api_router.include_router(websocket_router)
api_router.include_router(evidence_router)
