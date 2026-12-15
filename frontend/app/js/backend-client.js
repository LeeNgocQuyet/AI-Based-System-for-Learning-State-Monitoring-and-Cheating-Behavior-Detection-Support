/**
 * EduFocus — Backend REST & WebSocket Client (T19 / T25)
 * Uses canonical mappings from api-contract.js with graceful offline Demo fallback.
 */

import {
  API_BASE_URL,
  BACKEND_TO_UI_ROLE,
  SESSION_TYPE_TO_BACKEND,
  buildBrowserEventPayload,
  buildSessionWsUrl,
  buildTeacherWsUrl,
} from './api-contract.js';

const TOKEN_KEY = 'edufocus-access-token';
const BACKEND_SESSION_MAP_KEY = 'edufocus-backend-sessions';

export const EVENT_LABELS_VI = Object.freeze({
  EYES_CLOSED_LONG: 'Dấu hiệu buồn ngủ / nhắm mắt kéo dài',
  YAWN_DETECTED: 'Dấu hiệu mở miệng / ngáp',
  HEAD_NOD_DETECTED: 'Gật đầu / cúi đầu kéo dài',
  LOOK_AWAY_DETECTED: 'Hướng đầu lệch màn hình',
  FACE_NOT_DETECTED: 'Tạm không thấy khuôn mặt',
  MULTIPLE_FACES_DETECTED: 'Nhiều hơn 1 khuôn mặt',
  PHONE_DETECTED: 'Vật thể giống điện thoại',
  TAB_HIDDEN: 'Rời khỏi tab học/thi',
  CAMERA_LOST: 'Mất kết nối camera',
  CONNECTION_LOST: 'Gián đoạn kết nối hệ thống',
});

export function getAccessToken() {
  try {
    return sessionStorage.getItem(TOKEN_KEY) || null;
  } catch (e) {
    return null;
  }
}

export function setAccessToken(token) {
  try {
    if (token) sessionStorage.setItem(TOKEN_KEY, token);
    else sessionStorage.removeItem(TOKEN_KEY);
  } catch (e) {}
}

export function isValidUuid(value) {
  return typeof value === 'string' &&
    /^[0-9a-f]{8}-[0-9a-f]{4}-[1-5][0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$/i.test(value);
}

export function mapUiSessionToBackendId(uiSessionId, backendSessionId) {
  try {
    const map = JSON.parse(sessionStorage.getItem(BACKEND_SESSION_MAP_KEY) || '{}');
    map[uiSessionId] = backendSessionId;
    sessionStorage.setItem(BACKEND_SESSION_MAP_KEY, JSON.stringify(map));
  } catch (e) {}
}

export function resolveBackendSessionId(uiSessionId) {
  if (isValidUuid(uiSessionId)) return uiSessionId;
  try {
    const map = JSON.parse(sessionStorage.getItem(BACKEND_SESSION_MAP_KEY) || '{}');
    return map[uiSessionId] || null;
  } catch (e) {
    return null;
  }
}

async function apiRequest(path, { method = 'GET', body = undefined, auth = true, retryRefresh = true } = {}) {
  const headers = { Accept: 'application/json' };
  if (body !== undefined) headers['Content-Type'] = 'application/json';
  const token = getAccessToken();
  if (auth && token) headers.Authorization = `Bearer ${token}`;

  const response = await fetch(`${API_BASE_URL}${path}`, {
    method,
    headers,
    credentials: 'include',
    body: body !== undefined ? JSON.stringify(body) : undefined,
  });

  if (response.status === 401 && auth && retryRefresh) {
    const refreshed = await tryRefreshAccessToken();
    if (refreshed) {
      return apiRequest(path, { method, body, auth, retryRefresh: false });
    }
  }

  let payload = null;
  const text = await response.text();
  if (text) {
    try { payload = JSON.parse(text); } catch (e) { payload = { detail: text }; }
  }

  if (!response.ok) {
    const detail = payload && payload.detail
      ? (typeof payload.detail === 'string' ? payload.detail : JSON.stringify(payload.detail))
      : `HTTP ${response.status}`;
    const err = new Error(detail);
    err.status = response.status;
    throw err;
  }
  return payload;
}

export async function tryRefreshAccessToken() {
  try {
    const res = await fetch(`${API_BASE_URL}/auth/refresh`, {
      method: 'POST',
      headers: { Accept: 'application/json' },
      credentials: 'include',
    });
    if (!res.ok) return false;
    const data = await res.json();
    if (data && data.access_token) {
      setAccessToken(data.access_token);
      return true;
    }
  } catch (e) {}
  return false;
}

export async function backendLogin(email, password) {
  const data = await apiRequest('/auth/login', {
    method: 'POST',
    auth: false,
    retryRefresh: false,
    body: { email, password },
  });
  setAccessToken(data.access_token);
  const u = data.user;
  return {
    id: u.user_id,
    name: u.full_name,
    email: u.email,
    role: BACKEND_TO_UI_ROLE[u.role] || 'student',
    backendRole: u.role,
    backendConnected: true,
  };
}

export async function backendRegister(fullName, email, password) {
  const res = await apiRequest('/auth/register', {
    method: 'POST',
    auth: false,
    retryRefresh: false,
    body: { full_name: fullName, email, password },
  });
  const u = res.data;
  return {
    id: u.user_id,
    name: u.full_name,
    email: u.email,
    role: BACKEND_TO_UI_ROLE[u.role] || 'student',
    backendRole: u.role,
    backendConnected: true,
  };
}

export async function backendLogout() {
  const token = getAccessToken();
  if (token) {
    try {
      await apiRequest('/auth/logout', { method: 'POST', retryRefresh: false });
    } catch (e) {}
  }
  setAccessToken(null);
}

export async function createBackendSession(uiType = 'Phiên học') {
  const normalized = uiType === 'Phiên thi' || uiType === 'EXAM' || uiType === 'exam' ? 'EXAM' : 'LEARNING';
  const sessionType = SESSION_TYPE_TO_BACKEND[normalized] || 'LEARNING';
  const res = await apiRequest('/sessions', {
    method: 'POST',
    body: { session_type: sessionType },
  });
  return res.data;
}

export async function pauseBackendSession(backendSessionId) {
  const res = await apiRequest(`/sessions/${encodeURIComponent(backendSessionId)}/status`, {
    method: 'PATCH',
    body: { status: 'PAUSED' },
  });
  return res.data;
}

export async function resumeBackendSession(backendSessionId) {
  const res = await apiRequest(`/sessions/${encodeURIComponent(backendSessionId)}/start`, {
    method: 'POST',
  });
  return res.data;
}

export async function endBackendSession(backendSessionId) {
  const res = await apiRequest(`/sessions/${encodeURIComponent(backendSessionId)}/end`, {
    method: 'POST',
  });
  return res.data;
}

export async function fetchClassSessionsFromBackend() {
  if (!getAccessToken()) return null;
  try {
    const res = await apiRequest('/class-sessions');
    return (res && res.data) || [];
  } catch (e) {
    return null;
  }
}

export async function publishClassSessionToBackend(session, teacherName = null) {
  if (!getAccessToken() || !session) return null;
  try {
    const res = await apiRequest('/class-sessions', {
      method: 'POST',
      body: {
        id: session.id,
        course_id: session.courseId,
        type: session.type,
        title: session.title,
        duration: Number(session.duration) || 90,
        status: session.status || 'Đang diễn ra',
        started_at: session.startedAt || new Date().toISOString(),
        started_label: session.startedLabel || 'Vừa bắt đầu',
        teacher_name: teacherName,
      },
    });
    return res ? res.data : null;
  } catch (e) {
    return null;
  }
}

export async function joinClassSessionOnBackend(sessionId, studentId, studentName, backendSessionId = null) {
  if (!getAccessToken() || !sessionId) return null;
  const res = await apiRequest(`/class-sessions/${encodeURIComponent(sessionId)}/join`, {
    method: 'POST',
    body: {
      student_id: String(studentId),
      student_name: studentName || String(studentId),
      status: 'stable',
      backend_session_id: backendSessionId || null,
    },
  });
  return res ? res.data : null;
}

export async function leaveClassSessionOnBackend(sessionId, studentId) {
  if (!getAccessToken() || !sessionId || !studentId) return null;
  try {
    const res = await apiRequest(`/class-sessions/${encodeURIComponent(sessionId)}/leave`, {
      method: 'POST',
      body: { student_id: String(studentId) },
    });
    return res ? res.data : null;
  } catch (e) {
    return null;
  }
}

export async function endClassSessionOnBackend(sessionId) {
  if (!getAccessToken() || !sessionId) return null;
  const res = await apiRequest(`/class-sessions/${encodeURIComponent(sessionId)}/end`, {
    method: 'POST',
  });
  return res ? res.data : null;
}

export async function sendBrowserEventToBackend(uiSessionId, uiEventType, durationMs = null, metadata = {}) {
  const token = getAccessToken();
  const backendSessionId = resolveBackendSessionId(uiSessionId);
  if (!token || !backendSessionId) return null;

  const payload = buildBrowserEventPayload({
    sessionId: backendSessionId,
    uiEventType,
    durationMs,
    metadata,
  });
  const res = await apiRequest(`/sessions/${encodeURIComponent(backendSessionId)}/events`, {
    method: 'POST',
    body: payload,
  });
  return res ? res.data : null;
}

export async function fetchTeacherSessions() {
  const res = await apiRequest('/teacher/sessions?page=1&page_size=50');
  return (res && res.data) || [];
}

export async function fetchLearnerSessions() {
  const res = await apiRequest('/sessions/mine?page=1&page_size=50');
  return (res && res.data) || [];
}

export async function fetchSessionEvents(backendSessionId) {
  const res = await apiRequest(`/sessions/${encodeURIComponent(backendSessionId)}/events?page=1&page_size=100`);
  return (res && res.data) || [];
}

export async function uploadEventEvidence(backendSessionId, eventId, imageBlob, retryRefresh = true) {
  let token = getAccessToken();
  if (!token) throw new Error('Authentication required');

  const form = new FormData();
  form.append('file', imageBlob, 'evidence.jpg');
  const response = await fetch(
    `${API_BASE_URL}/sessions/${encodeURIComponent(backendSessionId)}/events/${encodeURIComponent(eventId)}/evidence`,
    {
      method: 'POST',
      headers: { Authorization: `Bearer ${token}`, Accept: 'application/json' },
      credentials: 'include',
      body: form,
    },
  );
  if (response.status === 401 && retryRefresh && await tryRefreshAccessToken()) {
    return uploadEventEvidence(backendSessionId, eventId, imageBlob, false);
  }
  if (!response.ok) {
    const payload = await response.json().catch(() => ({}));
    throw new Error(payload.detail || `HTTP ${response.status}`);
  }
  const result = await response.json();
  return result.data;
}

export async function fetchEventEvidence(backendSessionId, evidenceId, retryRefresh = true) {
  const token = getAccessToken();
  if (!token) throw new Error('Authentication required');
  const response = await fetch(
    `${API_BASE_URL}/sessions/${encodeURIComponent(backendSessionId)}/evidence/${encodeURIComponent(evidenceId)}`,
    {
      headers: { Authorization: `Bearer ${token}`, Accept: 'image/jpeg' },
      credentials: 'include',
    },
  );
  if (response.status === 401 && retryRefresh && await tryRefreshAccessToken()) {
    return fetchEventEvidence(backendSessionId, evidenceId, false);
  }
  if (!response.ok) {
    const payload = await response.json().catch(() => ({}));
    throw new Error(payload.detail || `HTTP ${response.status}`);
  }
  return response.blob();
}

export async function markEventReviewed(backendSessionId, eventId, isReviewed = true) {
  const res = await apiRequest(
    `/sessions/${encodeURIComponent(backendSessionId)}/events/${encodeURIComponent(eventId)}/review`,
    {
      method: 'PATCH',
      body: { is_reviewed: isReviewed },
    }
  );
  return res ? res.data : null;
}

export function connectRealtimeSocket(wsUrl, { onReady, onEvent, onAlert, onSessionEnded, onClose } = {}) {
  let ws = null;
  let pingTimer = null;
  let closedByCaller = false;

  try {
    ws = new WebSocket(wsUrl);
  } catch (err) {
    if (onClose) onClose(err);
    return () => {};
  }

  ws.addEventListener('open', () => {
    pingTimer = setInterval(() => {
      if (ws && ws.readyState === WebSocket.OPEN) {
        ws.send('ping');
      }
    }, 20000);
  });

  ws.addEventListener('message', (msg) => {
    try {
      const payload = JSON.parse(msg.data);
      if (payload.type === 'connection.ready' && onReady) onReady(payload);
      else if (payload.type === 'event.created' && onEvent) onEvent(payload.data, payload);
      else if (payload.type === 'alert.triggered' && onAlert) onAlert(payload.data, payload);
      else if (payload.type === 'session.ended' && onSessionEnded) onSessionEnded(payload);
    } catch (e) {}
  });

  ws.addEventListener('close', () => {
    if (pingTimer) { clearInterval(pingTimer); pingTimer = null; }
    if (!closedByCaller && onClose) onClose();
  });

  return function disconnect() {
    closedByCaller = true;
    if (pingTimer) { clearInterval(pingTimer); pingTimer = null; }
    if (ws && (ws.readyState === WebSocket.OPEN || ws.readyState === WebSocket.CONNECTING)) {
      try { ws.close(); } catch (e) {}
    }
  };
}

export function connectLearnerSessionSocket(uiSessionId, handlers = {}) {
  const token = getAccessToken();
  const backendSessionId = resolveBackendSessionId(uiSessionId);
  if (!token || !backendSessionId) return () => {};
  return connectRealtimeSocket(buildSessionWsUrl(backendSessionId, token), handlers);
}

export function connectTeacherLiveSocket(handlers = {}) {
  const token = getAccessToken();
  if (!token) return () => {};
  return connectRealtimeSocket(buildTeacherWsUrl(token), handlers);
}
