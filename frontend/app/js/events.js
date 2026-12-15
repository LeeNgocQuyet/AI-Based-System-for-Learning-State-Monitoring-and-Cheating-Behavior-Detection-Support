/**
 * EduFocus — Page Visibility API, Backend Browser Event Sync & Event Logging
 */

import { sendBrowserEventToBackend, EVENT_LABELS_VI } from './backend-client.js';

const EV_PREFIX = 'edufocus-events-';

/**
 * Initialize visibility tracking for a session.
 * Emits canonical TAB_HIDDEN events to Backend API when connected.
 * @param {string} sessionId
 * @param {Function} [onBrowserSignal]
 * @returns {Function} cleanup
 */
export function initVisibilityTracking(sessionId, onBrowserSignal = null) {
  if (!sessionId) return () => {};
  let hiddenAt = null;

  function handleVisibilityChange() {
    const now = new Date();
    const isoTime = now.toISOString();
    const displayTime = now.toLocaleTimeString('vi-VN', {
      hour: '2-digit', minute: '2-digit', second: '2-digit'
    });

    if (document.hidden) {
      hiddenAt = Date.now();
      appendEvent(sessionId, {
        type: 'tab_hidden',
        timestamp: isoTime,
        displayTime,
        label: 'Rời khỏi tab',
        description: 'Trang học tập bị ẩn (chuyển tab hoặc thu nhỏ cửa sổ).'
      });
    } else {
      const duration = hiddenAt ? Math.max(0, Date.now() - hiddenAt) : null;
      hiddenAt = null;
      appendEvent(sessionId, {
        type: 'tab_visible',
        timestamp: isoTime,
        displayTime,
        label: 'Quay lại tab',
        description: duration != null
          ? `Quay lại trang học tập sau ${(duration / 1000).toFixed(1)} giây.`
          : 'Quay lại trang học tập.'
      });
      // Sync canonical TAB_HIDDEN with measured duration_ms to Backend
      sendBrowserEventToBackend(sessionId, 'tab_hidden', duration, {
        visibility_state: 'hidden_to_visible',
      })
        .then((evData) => {
          if (typeof onBrowserSignal === 'function') {
            onBrowserSignal('TAB_HIDDEN', duration, evData);
          }
        })
        .catch(() => {
          if (typeof onBrowserSignal === 'function') {
            onBrowserSignal('TAB_HIDDEN', duration, null);
          }
        });
    }
  }

  document.addEventListener('visibilitychange', handleVisibilityChange);
  return function cleanup() {
    document.removeEventListener('visibilitychange', handleVisibilityChange);
  };
}

export function appendEvent(sessionId, event) {
  try {
    const key = EV_PREFIX + sessionId;
    const existing = JSON.parse(sessionStorage.getItem(key) || '[]');
    if (event.eventId && existing.some(e => e.eventId === event.eventId)) {
      return;
    }
    existing.push(event);
    sessionStorage.setItem(key, JSON.stringify(existing));
  } catch (e) { console.warn('appendEvent error', e); }
}

export function appendBackendEvent(sessionId, backendEv) {
  if (!sessionId || !backendEv) return;
  const ts = backendEv.occurred_at ? new Date(backendEv.occurred_at) : new Date();
  appendEvent(sessionId, {
    eventId: backendEv.event_id,
    type: backendEv.event_type,
    severity: backendEv.severity,
    timestamp: ts.toISOString(),
    displayTime: ts.toLocaleTimeString('vi-VN', {
      hour: '2-digit', minute: '2-digit', second: '2-digit',
    }),
    label: EVENT_LABELS_VI[backendEv.event_type] || backendEv.event_type,
    description: backendEv.message || '',
    evidenceId: backendEv.metadata?.evidence?.evidence_id || null,
  });
}

export function attachEvidenceToEvent(sessionId, eventId, evidenceId) {
  if (!sessionId || !eventId || !evidenceId) return;
  const key = EV_PREFIX + sessionId;
  try {
    const existing = JSON.parse(sessionStorage.getItem(key) || '[]');
    const event = existing.find(item => item.eventId === eventId);
    if (!event) return;
    event.evidenceId = evidenceId;
    sessionStorage.setItem(key, JSON.stringify(existing));
  } catch (e) {
    console.warn('attachEvidenceToEvent error', e);
  }
}

export function getSessionEvents(sessionId) {
  try {
    return JSON.parse(sessionStorage.getItem(EV_PREFIX + sessionId) || '[]');
  } catch (e) { return []; }
}

export function clearSessionEvents(sessionId) {
  try { sessionStorage.removeItem(EV_PREFIX + sessionId); } catch (e) {}
}

export function addManualEvent(sessionId, type, label, description) {
  const now = new Date();
  appendEvent(sessionId, {
    type, label, description,
    timestamp: now.toISOString(),
    displayTime: now.toLocaleTimeString('vi-VN', {
      hour: '2-digit', minute: '2-digit', second: '2-digit'
    })
  });
}
