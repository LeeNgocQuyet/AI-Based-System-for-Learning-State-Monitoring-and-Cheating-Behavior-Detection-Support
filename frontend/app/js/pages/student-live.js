/**
 * EduFocus — Student Live Session Page (T18 / T19 / T23 / T25)
 * Real session timer + Page Visibility tracking + live webcam + Backend WebSocket + HCI A/B Study mode.
 */

import { renderShell } from './shell.js';
import {
  getSession,
  getCourse,
  studentJoinSession,
  studentLeaveSession,
  updateSession,
  upsertSyncedClassSessions,
} from '../data.js';
import { getCurrentUser } from '../auth.js';
import { esc, badge, btn, toast, initials } from '../ui.js';
import { navigate, getParam } from '../router.js';
import { startTimer, pauseTimer, resumeTimer, stopTimer } from '../session.js';
import {
  initVisibilityTracking,
  getSessionEvents,
  addManualEvent,
  appendBackendEvent,
  attachEvidenceToEvent,
} from '../events.js';
import {
  attachToVideo,
  captureVideoFrame,
  getCurrentCameraStream,
  requestCamera,
  stopCurrentCamera,
} from '../camera.js';
import { startAiSession, sendAiFrame, stopAiSession } from '../ai-client.js';
import {
  resolveBackendSessionId,
  getAccessToken,
  pauseBackendSession,
  resumeBackendSession,
  sendBrowserEventToBackend,
  connectLearnerSessionSocket,
  fetchClassSessionsFromBackend,
  leaveClassSessionOnBackend,
  tryRefreshAccessToken,
  uploadEventEvidence,
  EVENT_LABELS_VI,
} from '../backend-client.js';
import {
  getHciMode,
  setHciMode,
  presentHciAlert,
  clearHciAlert,
  PILOT_5MIN_SCRIPT,
  PILOT_QUIZ_QUESTIONS,
} from '../hci-ab.js';

let _paused       = false;
let _cleanupVis   = null;
let _disconnectWs = null;
let _sessionId    = null;
let _liveStream   = null;
let _pilotTimers  = [];
let _pilotState   = null;
let _aiSessionId  = null;
let _aiFrameTimer = null;
let _aiFrameInFlight = false;
let _aiMonitorActive = false;
let _classSyncTimer = null;
let _endingHandled = false;
const _uploadedEvidenceIds = new Set();

export function renderStudentLive(params = {}) {
  const sessionId = params.sessionId || getParam('sessionId');
  const courseId  = params.courseId  || getParam('courseId');
  const s = getSession(sessionId);
  const c = s ? getCourse(s.courseId || courseId) : null;
  const user = getCurrentUser();

  _sessionId = sessionId;

  if (!s || s.status !== 'Đang diễn ra') {
    return renderShell(`
<div class="empty">
  <h3>Phiên không còn hoạt động</h3>
  <p>Phiên học này đã kết thúc hoặc không tồn tại.</p>
  ${btn('Về trang chủ', 'student-home', 'primary')}
</div>`, 'student-home');
  }

  const events = getSessionEvents(sessionId);
  const backendUuid = resolveBackendSessionId(sessionId);
  const isExam = s.type === 'Phiên thi';
  const hciMode = getHciMode();

  const content = `
<div class="page-head">
  <div>
    <div class="eyebrow">PHIÊN ĐANG DIỄN RA</div>
    <h1 class="h1">${esc(s.title)}</h1>
    <p class="sub">${esc(c ? c.name : '')} · ${esc(s.type)} · ${s.duration} phút</p>
  </div>
  <div class="toolbar">
    <span id="ws-live-badge" class="badge ${backendUuid ? 'b-blue' : 'b-grey'}">
      ${backendUuid ? 'Đang nối WS…' : 'Chế độ cục bộ'}
    </span>
    <span id="ai-live-badge" class="badge ${backendUuid ? 'b-blue' : 'b-grey'}">
      ${backendUuid ? 'Đang khởi động AI…' : 'AI chưa kết nối'}
    </span>
    ${badge(s.type, isExam ? 'b-purple' : 'b-blue')}
    ${badge('Đang diễn ra', 'b-green')}
  </div>
</div>

<div class="live-session-layout">
  <!-- Left column: Camera + HCI A/B Study Panel -->
  <div style="display:flex;flex-direction:column;gap:16px">
    <div class="card" style="overflow:hidden;border-radius:16px">
      <div class="live-camera-panel" id="live-camera-panel">
        <video id="live-video" autoplay muted playsinline style="width:100%;height:100%;object-fit:cover;display:none;border-radius:16px"></video>
        <div id="live-camera-placeholder" style="display:flex;align-items:center;justify-content:center;flex-direction:column;gap:10px;color:#8da995;padding:40px;text-align:center">
          <span style="font-size:36px">📷</span>
          <strong>Camera chưa được kích hoạt</strong>
          <span style="font-size:12px">Nếu bạn vừa tải lại trang (F5) hoặc mất kết nối camera, hãy bấm nút bên dưới để bật lại.</span>
          <button type="button" class="btn primary btn-sm" id="btn-reconnect-camera">📷 Bật lại camera</button>
        </div>
        <div id="live-paused-overlay" class="paused-overlay" style="display:none">
          ⏸ Đã tạm dừng
          <span>Nhấn "Tiếp tục" để tiếp tục phiên</span>
        </div>
        <div class="live-camera-overlay"></div>
      </div>
      <div style="padding:14px 16px;background:#fff;display:flex;align-items:center;justify-content:space-between;gap:12px;flex-wrap:wrap">
        <div>
          <div class="eyebrow" style="margin-bottom:2px">THỜI GIAN PHIÊN</div>
          <div class="session-clock-large" id="live-clock">00:00</div>
        </div>
        <div class="session-controls">
          ${!isExam ? `
          <button class="btn secondary" id="btn-pause-resume">
            <span id="pause-label">⏸ Tạm dừng</span>
          </button>` : ''}
          <button class="btn danger" id="btn-leave-session">Rời phiên</button>
        </div>
      </div>
    </div>

    <!-- HCI A/B Evaluation & Pilot Script Card (T23 / T25 / T27) -->
    <div class="card pad">
      <div class="row between wrap" style="gap:10px;margin-bottom:10px">
        <div>
          <div class="eyebrow">CHẾ ĐỘ HIỂN THỊ CẢNH BÁO &amp; PILOT HCI (A/B)</div>
          <h3 class="section-title" style="margin-top:2px">So sánh giao diện thông báo A vs B</h3>
        </div>
        <div style="display:flex;gap:6px;flex-wrap:wrap">
          <button type="button" id="btn-hci-mode-a" class="btn ${hciMode === 'A' ? 'primary' : 'secondary'} btn-sm">
            Bản A (Baseline thô)
          </button>
          <button type="button" id="btn-hci-mode-b" class="btn ${hciMode === 'B' ? 'primary' : 'secondary'} btn-sm">
            Bản B (HCI minh bạch)
          </button>
        </div>
      </div>
      <p style="font-size:12.5px;color:var(--muted);margin-bottom:12px">
        <strong id="hci-mode-desc">
          ${hciMode === 'B'
            ? 'Đang bật Phiên bản B: thẻ góc phải <= 12 từ, tự thu gọn sau 4s, tách riêng trạng thái kỹ thuật và có nút "Báo nhận diện nhầm".'
            : 'Đang bật Phiên bản A: popup chặn giữa màn hình kèm âm báo, nhãn thô, gộp lỗi kỹ thuật vào cảnh báo.'}
        </strong>
      </p>
      <div style="display:flex;gap:8px;flex-wrap:wrap">
        <button type="button" id="btn-pilot-run-1x" class="btn primary btn-sm">▶ Chạy kịch bản Pilot 5 phút (Chuẩn 1×)</button>
        <button type="button" id="btn-pilot-run-15x" class="btn secondary btn-sm">⚡ Chạy thử nhanh 15× (20 giây)</button>
        <button type="button" id="btn-pilot-stop" class="btn secondary btn-sm" style="display:none">■ Dừng kịch bản</button>
      </div>
      <div id="pilot-quiz-area" style="margin-top:14px"></div>
    </div>
  </div>

  <!-- Info panel -->
  <div class="live-info-panel">
    <!-- Student info -->
    <div class="card pad">
      <div class="eyebrow" style="margin-bottom:10px">THÔNG TIN CỦA BẠN</div>
      <div class="student-cell" style="margin-bottom:12px">
        <div class="mini-avatar" style="width:40px;height:40px;font-size:13px">${esc(initials(user.name))}</div>
        <div>
          <div class="student-name">${esc(user.name)}</div>
          <div class="student-id">${esc(user.email || user.id)}</div>
        </div>
      </div>
      <div class="status-row"><span>Trạng thái</span>${badge('Đang tham gia', 'b-green')}</div>
      <div class="status-row"><span>Lớp</span><strong>${esc(c ? c.name : '—')}</strong></div>
      <div class="status-row"><span>Phiên</span><strong>${esc(s.type)}</strong></div>
    </div>

    <!-- Events panel -->
    <div class="card pad">
      <div class="row between" style="margin-bottom:10px">
        <div class="eyebrow">SỰ KIỆN ĐÃ GHI NHẬN</div>
        <span id="events-count" class="badge b-grey">${events.length}</span>
      </div>
      <div class="events-scroll" id="events-list">
        ${renderEventsList(events)}
      </div>
      <p class="footer-note" style="margin-top:8px">
        ${isExam
          ? 'Sự kiện chuyển tab (kèm ảnh chụp xác minh) và tín hiệu AI chỉ mô tả hành vi quan sát được để hỗ trợ xem xét, không phải kết luận gian lận.'
          : 'Tín hiệu AI chỉ hỗ trợ điểm danh và nhắc nhở tập trung (không theo dõi chuyển tab trong phiên học).'}
      </p>
    </div>

    <!-- Notice -->
    <div class="notice ${isExam ? 'warn' : 'info'}">
      <span>${isExam ? '⚠' : 'ℹ'}</span>
      <span>${isExam
        ? 'Bạn đang trong phiên thi (không hỗ trợ tạm dừng). Tránh chuyển tab ngoài phạm vi cho phép — hệ thống sẽ ghi nhận và chụp ảnh khi quay lại tab.'
        : 'Chế độ học tập chỉ hỗ trợ điểm danh và tăng tính tập trung (không ghi nhận chuyển tab).'}</span>
    </div>
  </div>
</div>`;

  return renderShell(content, 'student-home');
}

export function initStudentLive(params = {}) {
  const sessionId = params.sessionId || getParam('sessionId');
  const courseId  = params.courseId  || getParam('courseId');
  const user      = getCurrentUser();
  const backendUuid = resolveBackendSessionId(sessionId);

  _sessionId = sessionId;
  _paused    = false;
  _endingHandled = false;
  _uploadedEvidenceIds.clear();

  const currentSession = getSession(sessionId);
  const isExam = currentSession && currentSession.type === 'Phiên thi';

  if (user && sessionId) {
    studentJoinSession(sessionId, user.id, user.name);
    addManualEvent(sessionId, 'joined', 'Tham gia phiên', 'Sinh viên đã vào phiên học.');
  }

  // Attach camera stream if available from prepare page & monitor physical disconnect
  const liveVideo  = document.getElementById('live-video');
  const camHolder  = document.getElementById('live-camera-placeholder');
  const reconnectCamBtn = document.getElementById('btn-reconnect-camera');

  function bindCameraStream(stream) {
    _liveStream = stream;
    if (!stream || !stream.active || !liveVideo) return;
    attachToVideo(stream, liveVideo);
    liveVideo.style.display = 'block';
    if (camHolder) camHolder.style.display = 'none';
    stream.getVideoTracks().forEach(track => {
      track.addEventListener('ended', () => {
        liveVideo.style.display = 'none';
        if (camHolder) camHolder.style.display = 'flex';
        addManualEvent(sessionId, 'CAMERA_LOST', 'Mất kết nối camera', 'Thiết bị webcam bị ngắt kết nối.');
        updateEventsList();
        sendBrowserEventToBackend(sessionId, 'camera_lost', null, { reason: 'track_ended' }).catch(() => {});
        presentHciAlert({ eventType: 'CAMERA_LOST' });
      });
    });
  }

  bindCameraStream(getCurrentCameraStream());

  if (reconnectCamBtn) {
    reconnectCamBtn.addEventListener('click', async () => {
      reconnectCamBtn.disabled = true;
      reconnectCamBtn.textContent = 'Đang bật camera…';
      try {
        const stream = await requestCamera();
        bindCameraStream(stream);
        toast('Đã kết nối lại camera.');
        if (backendUuid && !_aiSessionId) {
          startAiMonitor(backendUuid, liveVideo);
        }
      } catch (err) {
        toast(err.message || 'Không thể bật lại camera.');
      } finally {
        reconnectCamBtn.disabled = false;
        reconnectCamBtn.textContent = '📷 Bật lại camera';
      }
    });
  }

  // Start drift-free wall-clock timer
  const clockEl = document.getElementById('live-clock');
  startTimer(sessionId, (elapsed, formatted) => {
    if (clockEl) clockEl.textContent = formatted;
  });

  // Visibility tracking: ONLY enabled in EXAM sessions (capture webcam snapshot on return)
  if (isExam) {
    _cleanupVis = initVisibilityTracking(sessionId, (sigType, durationMs, evData) => {
      updateEventsList();
      presentHciAlert({ eventType: sigType, durationMs });
      if (backendUuid && evData && evData.event_id) {
        captureAndUploadEvidence(backendUuid, evData, liveVideo);
      }
    });
    document.addEventListener('visibilitychange', updateEventsList);
  }

  // Realtime WebSocket subscription when connected to Backend
  const wsBadge = document.getElementById('ws-live-badge');
  if (backendUuid) {
    _disconnectWs = connectLearnerSessionSocket(sessionId, {
      onReady: () => {
        if (wsBadge) {
          wsBadge.textContent = '● WS LIVE';
          wsBadge.className = 'badge b-green';
        }
      },
      onEvent: (evData) => {
        appendBackendEvent(sessionId, evData);
        updateEventsList();
        if (evData && evData.event_type && evData.event_type !== 'CONNECTION_LOST') {
          captureAndUploadEvidence(backendUuid, evData, liveVideo);
        }
      },
      onAlert: (evData) => {
        presentHciAlert({
          eventType: evData.event_type,
          durationMs: evData.duration_ms,
        });
        captureAndUploadEvidence(backendUuid, evData, liveVideo);
      },
      onSessionEnded: () => {
        handleInstructorEndedSession(sessionId);
      },
      onClose: () => {
        if (wsBadge) {
          wsBadge.textContent = 'WS gián đoạn';
          wsBadge.className = 'badge b-amber';
        }
      },
    });
    startAiMonitor(backendUuid, liveVideo);
    _classSyncTimer = setInterval(async () => {
      const remote = await fetchClassSessionsFromBackend();
      if (!remote) return;
      upsertSyncedClassSessions(remote);
      const updated = getSession(sessionId);
      if (updated && updated.status !== 'Đang diễn ra') {
        handleInstructorEndedSession(sessionId);
      }
    }, 4000);
  }

  // Pause / Resume (LEARNING sessions only)
  const pauseBtn     = document.getElementById('btn-pause-resume');
  const pauseLabel   = document.getElementById('pause-label');
  const pauseOverlay = document.getElementById('live-paused-overlay');

  if (pauseBtn) {
    pauseBtn.addEventListener('click', async () => {
      pauseBtn.disabled = true;
      try {
        if (_paused) {
          if (backendUuid) await resumeBackendSession(backendUuid).catch(() => {});
          _paused = false;
          resumeTimer(sessionId, (elapsed, formatted) => {
            if (clockEl) clockEl.textContent = formatted;
          });
          if (pauseLabel)   pauseLabel.textContent = '⏸ Tạm dừng';
          if (pauseOverlay) pauseOverlay.style.display = 'none';
          addManualEvent(sessionId, 'resumed', 'Tiếp tục phiên', 'Đã tiếp tục phiên học.');
        } else {
          if (backendUuid) await pauseBackendSession(backendUuid).catch(() => {});
          _paused = true;
          pauseTimer(sessionId);
          if (pauseLabel)   pauseLabel.textContent = '▶ Tiếp tục';
          if (pauseOverlay) pauseOverlay.style.display = 'flex';
          addManualEvent(sessionId, 'paused', 'Tạm dừng phiên', 'Sinh viên đã tạm dừng phiên học.');
        }

        updateEventsList();
      } finally {
        pauseBtn.disabled = false;
      }
    });
  }

  // Leave / End session
  const leaveBtn = document.getElementById('btn-leave-session');
  if (leaveBtn) {
    leaveBtn.addEventListener('click', () => showLeaveModal(sessionId, courseId, backendUuid));
  }

  // HCI A/B Controls & Automated Pilot Study Runner
  initHciPilotControls(sessionId);

  // Cleanup on navigate away or browser Back button
  window.__edufocus_live_cleanup = () => cleanupLivePage(sessionId);
}

function handleInstructorEndedSession(sessionId) {
  if (_endingHandled) return;
  _endingHandled = true;
  if (sessionId) updateSession(sessionId, { status: 'Đã kết thúc' });
  cleanupLivePage(sessionId);
  if (_liveStream) {
    _liveStream.getTracks().forEach(t => t.stop());
    _liveStream = null;
  }
  stopCurrentCamera();
  const modalRoot = document.getElementById('modal-root');
  if (modalRoot) modalRoot.innerHTML = '';
  toast('Giảng viên đã kết thúc phiên.');
  navigate('student-home');
}

async function startAiMonitor(backendSessionId, videoElement) {
  const aiBadge = document.getElementById('ai-live-badge');
  if (!backendSessionId || !videoElement) return;
  if (!_liveStream || !_liveStream.active) {
    if (aiBadge) {
      aiBadge.textContent = 'AI tắt (chưa có camera)';
      aiBadge.className = 'badge b-grey';
    }
    return;
  }

  _aiMonitorActive = true;

  const setAiBadge = (text, cls) => {
    if (!aiBadge || !aiBadge.isConnected) return;
    aiBadge.textContent = text;
    aiBadge.className = `badge ${cls}`;
  };

  async function ensureAiSession() {
    await tryRefreshAccessToken();
    let token = getAccessToken();
    if (!token) throw new Error('Authentication required');
    try {
      return await startAiSession(backendSessionId, token);
    } catch (err) {
      if (err.status !== 401 || !await tryRefreshAccessToken()) throw err;
      token = getAccessToken();
      return await startAiSession(backendSessionId, token);
    }
  }

  try {
    const aiSession = await ensureAiSession();
    if (!_aiMonitorActive) {
      stopAiSession(aiSession.ai_session_id);
      return;
    }
    _aiSessionId = aiSession.ai_session_id;
    setAiBadge('● AI đang phân tích', 'b-green');

    let consecutiveErrors = 0;

    const scheduleNextFrame = (delayMs = 300) => {
      if (!_aiMonitorActive) return;
      _aiFrameTimer = setTimeout(processNextFrame, delayMs);
    };

    const processNextFrame = async () => {
      if (!_aiMonitorActive || !_aiSessionId) return;
      if (_paused) {
        setAiBadge('AI tạm dừng', 'b-grey');
        scheduleNextFrame(500);
        return;
      }
      if (!videoElement.isConnected) return;
      if (!videoElement.videoWidth || videoElement.readyState < 2) {
        scheduleNextFrame(250);
        return;
      }
      if (_aiFrameInFlight) {
        scheduleNextFrame(150);
        return;
      }

      _aiFrameInFlight = true;
      try {
        const blob = await captureVideoFrame(videoElement);
        const result = await sendAiFrame(_aiSessionId, blob);
        consecutiveErrors = 0;

        if (result && result.session_ended) {
          handleInstructorEndedSession(_sessionId);
          return;
        }
        if (result && Array.isArray(result.delivery_errors) && result.delivery_errors.length) {
          console.warn('AI event delivery warnings:', result.delivery_errors);
        }
        setAiBadge('● AI đang phân tích', 'b-green');
        scheduleNextFrame(300);
      } catch (err) {
        consecutiveErrors += 1;
        if (err.status === 401) {
          const refreshed = await tryRefreshAccessToken();
          if (refreshed) {
            try {
              const restarted = await startAiSession(backendSessionId, getAccessToken());
              _aiSessionId = restarted.ai_session_id;
              consecutiveErrors = 0;
              setAiBadge('● AI đang phân tích', 'b-green');
              scheduleNextFrame(300);
              return;
            } catch (restartError) {
              console.warn('AI session refresh failed', restartError);
            }
          }
          setAiBadge('AI mất xác thực', 'b-red');
          if (consecutiveErrors < 5) scheduleNextFrame(1000);
          return;
        }
        if (err.status === 404) {
          try {
            const restarted = await startAiSession(backendSessionId, getAccessToken());
            _aiSessionId = restarted.ai_session_id;
            consecutiveErrors = 0;
            setAiBadge('● AI đang phân tích', 'b-green');
            scheduleNextFrame(300);
            return;
          } catch (restartError) {
            console.warn('AI session restart failed', restartError);
          }
        }
        if (err.status === 400) {
          console.warn('AI skipped an invalid frame', err);
          scheduleNextFrame(300);
          return;
        }
        setAiBadge('AI gián đoạn', 'b-amber');
        scheduleNextFrame(Math.min(3000, 500 * consecutiveErrors));
      } finally {
        _aiFrameInFlight = false;
      }
    };

    scheduleNextFrame(200);
  } catch (err) {
    setAiBadge('AI không kết nối', 'b-red');
    console.warn('AI monitor unavailable', err);
  }
}

async function captureAndUploadEvidence(backendSessionId, eventData, videoElement) {
  if (!backendSessionId || !eventData?.event_id || !videoElement) return;
  if (_uploadedEvidenceIds.has(eventData.event_id)) return;
  if (!videoElement.videoWidth || !videoElement.videoHeight) return;
  _uploadedEvidenceIds.add(eventData.event_id);
  try {
    const blob = await captureVideoFrame(videoElement);
    const evidence = await uploadEventEvidence(backendSessionId, eventData.event_id, blob);
    attachEvidenceToEvent(_sessionId, eventData.event_id, evidence.evidence_id);
    updateEventsList();
  } catch (err) {
    _uploadedEvidenceIds.delete(eventData.event_id);
    console.warn('Evidence capture failed', err);
  }
}

function initHciPilotControls(sessionId) {
  const btnA    = document.getElementById('btn-hci-mode-a');
  const btnB    = document.getElementById('btn-hci-mode-b');
  const descEl  = document.getElementById('hci-mode-desc');
  const run1x   = document.getElementById('btn-pilot-run-1x');
  const run15x  = document.getElementById('btn-pilot-run-15x');
  const stopBtn = document.getElementById('btn-pilot-stop');

  function refreshModeButtons() {
    const mode = getHciMode();
    if (btnA) btnA.className = `btn ${mode === 'A' ? 'primary' : 'secondary'} btn-sm`;
    if (btnB) btnB.className = `btn ${mode === 'B' ? 'primary' : 'secondary'} btn-sm`;
    if (descEl) {
      descEl.textContent = mode === 'B'
        ? 'Đang bật Phiên bản B: thẻ góc phải <= 12 từ, tự thu gọn sau 4s, tách riêng trạng thái kỹ thuật và có nút "Báo nhận diện nhầm".'
        : 'Đang bật Phiên bản A: popup chặn giữa màn hình kèm âm báo, nhãn thô, gộp lỗi kỹ thuật vào cảnh báo.';
    }
  }

  btnA?.addEventListener('click', () => { setHciMode('A'); refreshModeButtons(); toast('Đã chuyển sang Phiên bản A (Baseline).'); });
  btnB?.addEventListener('click', () => { setHciMode('B'); refreshModeButtons(); toast('Đã chuyển sang Phiên bản B (HCI-Designed).'); });

  run1x?.addEventListener('click',  () => startPilotReplay(sessionId, 1));
  run15x?.addEventListener('click', () => startPilotReplay(sessionId, 15));
  stopBtn?.addEventListener('click', () => {
    stopPilotReplay();
    const area = document.getElementById('pilot-quiz-area');
    if (area) area.innerHTML = '';
  });
}

function stopPilotReplay() {
  _pilotTimers.forEach(id => clearTimeout(id));
  _pilotTimers = [];
  clearHciAlert();
  const stopBtn = document.getElementById('btn-pilot-stop');
  if (stopBtn) stopBtn.style.display = 'none';
}

function startPilotReplay(sessionId, speedFactor = 1) {
  stopPilotReplay();
  const stopBtn = document.getElementById('btn-pilot-stop');
  if (stopBtn) stopBtn.style.display = 'inline-flex';

  _pilotState = {
    mode: getHciMode(),
    speedFactor,
    startedAtMs: performance.now(),
    timings: {},
    quizCompletedSec: null,
    quizScore: null,
  };

  PILOT_5MIN_SCRIPT.forEach(step => {
    const delayMs = Math.round((step.atSec * 1000) / speedFactor);
    const tid = setTimeout(() => {
      addManualEvent(
        sessionId,
        step.code,
        `[Pilot ${getHciMode()}] ${EVENT_LABELS_VI[step.code] || step.code}`,
        step.note
      );
      updateEventsList();
      presentHciAlert({
        eventType: step.code,
        durationMs: step.code === 'HEAD_TURNED' ? 5200 : 2500,
        taskTag: step.taskTag,
        onInteraction: (res) => {
          if (_pilotState && res.taskTag) {
            _pilotState.timings[res.taskTag] = res;
            renderPilotMetricsSummary();
          }
        },
      });
    }, delayMs);
    _pilotTimers.push(tid);
  });

  renderPilotQuiz();
}

function renderPilotQuiz() {
  const area = document.getElementById('pilot-quiz-area');
  if (!area || !_pilotState) return;

  area.innerHTML = `
    <div style="border-top:1px solid #e4ece5;padding-top:12px">
      <div class="row between wrap" style="margin-bottom:8px">
        <strong>Bài trắc nghiệm Pilot HCI (5 câu hỏi · Phiên bản ${esc(_pilotState.mode)})</strong>
        <span class="badge b-blue">Tốc độ ${_pilotState.speedFactor}×</span>
      </div>
      <form id="pilot-quiz-form" style="display:flex;flex-direction:column;gap:12px">
        ${PILOT_QUIZ_QUESTIONS.map((item, idx) => `
          <div style="background:#f8fbf8;padding:10px 12px;border-radius:10px">
            <div style="font-weight:600;font-size:13px;margin-bottom:6px">${esc(item.q)}</div>
            ${item.options.map((opt, oIdx) => `
              <label style="display:flex;gap:8px;align-items:flex-start;font-size:12.5px;margin:4px 0;cursor:pointer">
                <input type="radio" name="pq-${idx}" value="${oIdx}" required style="margin-top:3px">
                <span>${esc(opt)}</span>
              </label>
            `).join('')}
          </div>
        `).join('')}
        <button type="submit" class="btn primary btn-sm" style="align-self:flex-start">Nộp 5 câu trắc nghiệm &amp; Chốt Task Timings</button>
      </form>
      <div id="pilot-metrics-box" style="margin-top:12px"></div>
    </div>`;

  document.getElementById('pilot-quiz-form')?.addEventListener('submit', (e) => {
    e.preventDefault();
    if (!_pilotState) return;
    let score = 0;
    PILOT_QUIZ_QUESTIONS.forEach((item, idx) => {
      const chosen = area.querySelector(`input[name="pq-${idx}"]:checked`);
      if (chosen && Number(chosen.value) === item.answer) score += 1;
    });
    _pilotState.quizScore = score;
    _pilotState.quizCompletedSec = Number(((performance.now() - _pilotState.startedAtMs) / 1000).toFixed(1));
    renderPilotMetricsSummary();
    toast(`Đã chốt kết quả Pilot Bản ${_pilotState.mode}: ${score}/5 điểm.`);
  });
}

function renderPilotMetricsSummary() {
  const box = document.getElementById('pilot-metrics-box');
  if (!box || !_pilotState) return;
  const t1 = _pilotState.timings.T1 ? `${_pilotState.timings.T1.reactionSec}s (${_pilotState.timings.T1.action})` : 'Chờ mốc 00:45…';
  const t2 = _pilotState.timings.T2
    ? `${_pilotState.timings.T2.reactionSec}s (${_pilotState.timings.T2.reason || _pilotState.timings.T2.action})`
    : 'Chờ mốc 01:40…';
  const t3 = _pilotState.timings.T3 ? `${_pilotState.timings.T3.reactionSec}s (${_pilotState.timings.T3.action})` : 'Chờ mốc 02:35…';
  const t4 = _pilotState.quizCompletedSec != null ? `${_pilotState.quizCompletedSec}s` : 'Chưa nộp bài';
  const sc = _pilotState.quizScore != null ? `${_pilotState.quizScore}/5` : '—';

  box.innerHTML = `
    <div class="notice good" style="display:block">
      <strong>Số đo Task Timings tự động — Phiên bản ${esc(_pilotState.mode)} (T23 / T27):</strong>
      <div style="font-size:12px;margin-top:6px;line-height:1.6">
        • <b>T1 (Hiểu lý do cảnh báo HEAD_TURNED):</b> ${esc(t1)}<br>
        • <b>T2 (Phản hồi cảnh báo sai MOUTH_OPEN):</b> ${esc(t2)}<br>
        • <b>T3 (Xử lý trạng thái kỹ thuật FACE_NOT_DETECTED):</b> ${esc(t3)}<br>
        • <b>T4 (Hoàn thành 5 câu hỏi):</b> ${esc(t4)} · <b>Điểm trắc nghiệm:</b> ${esc(sc)}
      </div>
    </div>`;
}

function updateEventsList() {
  const events  = getSessionEvents(_sessionId);
  const listEl  = document.getElementById('events-list');
  const countEl = document.getElementById('events-count');
  if (listEl)  listEl.innerHTML = renderEventsList(events);
  if (countEl) countEl.textContent = events.length;
}

function renderEventsList(events) {
  if (!events.length) {
    return `<div style="color:var(--muted);font-size:12px;text-align:center;padding:16px">Chưa có sự kiện nào được ghi nhận.</div>`;
  }
  return events.slice().reverse().map(e => `
<div class="event-item">
  <span class="event-time">${esc(e.displayTime || '')}</span>
  <div>
    <div class="event-label">${esc(e.label || e.type)}</div>
    <div style="font-size:11px;color:var(--muted)">${esc(e.description || '')}</div>
  </div>
</div>`).join('');
}

function showLeaveModal(sessionId, courseId, backendUuid) {
  const modalRoot = document.getElementById('modal-root');
  modalRoot.innerHTML = `
<div class="overlay" id="leave-overlay">
  <div class="modal" role="dialog" aria-modal="true" onclick="event.stopPropagation()">
    <h3>Rời phiên?</h3>
    <p>Bạn sẽ rời phiên này nhưng phiên vẫn tiếp tục cho các sinh viên khác. Chỉ giảng viên mới có thể kết thúc phiên.</p>
    <div class="modal-actions">
      <button class="btn secondary" id="cancel-leave">Ở lại phiên</button>
      <button class="btn danger" id="confirm-leave">Xác nhận rời</button>
    </div>
  </div>
</div>`;

  document.getElementById('leave-overlay').addEventListener('click', e => {
    if (e.target.id === 'leave-overlay') modalRoot.innerHTML = '';
  });
  document.getElementById('cancel-leave').addEventListener('click', () => modalRoot.innerHTML = '');
  document.getElementById('confirm-leave').addEventListener('click', async () => {
    const currentUser = getCurrentUser();
    if (currentUser && sessionId) {
      studentLeaveSession(sessionId, currentUser.id);
      if (currentUser.backendConnected) {
        await leaveClassSessionOnBackend(sessionId, currentUser.id);
      }
    }
    addManualEvent(sessionId, 'left', 'Rời phiên', 'Sinh viên đã rời phiên; phiên vẫn tiếp tục hoạt động.');
    cleanupLivePage(sessionId);
    if (_liveStream) {
      _liveStream.getTracks().forEach(t => t.stop());
      _liveStream = null;
    }
    stopCurrentCamera();
    modalRoot.innerHTML = '';
    toast('Đã rời phiên.');
    navigate('student-home');
  });
}

function cleanupLivePage(sessionId) {
  stopPilotReplay();
  if (sessionId) stopTimer(sessionId);
  _paused = false;

  if (_cleanupVis) { _cleanupVis(); _cleanupVis = null; }
  document.removeEventListener('visibilitychange', updateEventsList);

  if (_disconnectWs) { _disconnectWs(); _disconnectWs = null; }
  if (_classSyncTimer) { clearInterval(_classSyncTimer); _classSyncTimer = null; }
  _aiMonitorActive = false;
  if (_aiFrameTimer) { clearTimeout(_aiFrameTimer); clearInterval(_aiFrameTimer); _aiFrameTimer = null; }
  _aiFrameInFlight = false;
  stopAiSession(_aiSessionId);
  _aiSessionId = null;
}
