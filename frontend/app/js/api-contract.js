/**
 * EduFocus — Backend Integration Contract Helpers (T02 / T19)
 * Maps Frontend UI concepts (student/teacher, learning/exam, tab_hidden)
 * to canonical Backend API v1.0.0 enums and payloads.
 */

const _apiHost = (typeof window !== 'undefined' && window.location && window.location.hostname === '127.0.0.1')
  ? '127.0.0.1'
  : 'localhost';
export const API_BASE_URL = (typeof window !== 'undefined' && window.EDUFOCUS_API_BASE_URL)
  || `http://${_apiHost}:8000/api/v1`;

export const ROLE_TO_BACKEND = Object.freeze({
  student: 'LEARNER',
  teacher: 'INSTRUCTOR',
  LEARNER: 'LEARNER',
  INSTRUCTOR: 'INSTRUCTOR',
});

export const BACKEND_TO_UI_ROLE = Object.freeze({
  LEARNER: 'student',
  INSTRUCTOR: 'teacher',
});

export const SESSION_TYPE_TO_BACKEND = Object.freeze({
  learning: 'LEARNING',
  exam: 'EXAM',
  LEARNING: 'LEARNING',
  EXAM: 'EXAM',
});

export const BROWSER_EVENT_MAP = Object.freeze({
  tab_hidden: 'TAB_HIDDEN',
  camera_lost: 'CAMERA_LOST',
});

/**
 * Build a canonical Backend 1.0.0 EventIngest payload for browser events.
 */
export function buildBrowserEventPayload({ sessionId, uiEventType, durationMs = null, metadata = {} }) {
  const eventType = BROWSER_EVENT_MAP[uiEventType] || uiEventType;
  return {
    event_id: crypto.randomUUID(),
    schema_version: '1.0.0',
    session_id: sessionId,
    event_type: eventType,
    occurred_at: new Date().toISOString(),
    source: 'BROWSER',
    duration_ms: durationMs,
    confidence: null,
    metadata,
  };
}

/**
 * Build WebSocket URL for learner session or instructor live monitoring.
 */
export function buildSessionWsUrl(sessionId, accessToken) {
  const wsBase = API_BASE_URL.replace(/^http/, 'ws');
  return `${wsBase}/ws/sessions/${encodeURIComponent(sessionId)}?token=${encodeURIComponent(accessToken)}`;
}

export function buildTeacherWsUrl(accessToken) {
  const wsBase = API_BASE_URL.replace(/^http/, 'ws');
  return `${wsBase}/ws/teacher/live?token=${encodeURIComponent(accessToken)}`;
}
