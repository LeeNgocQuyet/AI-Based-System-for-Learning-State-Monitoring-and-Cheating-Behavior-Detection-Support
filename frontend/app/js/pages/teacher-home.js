/**
 * EduFocus — Teacher Home Page
 */

import { renderShell } from './shell.js';
import { getCourses, getSessions, getActiveSession, upsertSyncedClassSessions } from '../data.js';
import { getCurrentUser } from '../auth.js';
import { esc, badge, btn, initials, formatDate, toast } from '../ui.js';
import {
  fetchTeacherSessions,
  fetchSessionEvents,
  fetchClassSessionsFromBackend,
  endBackendSession,
  markEventReviewed,
  connectTeacherLiveSocket,
  fetchEventEvidence,
  EVENT_LABELS_VI,
} from '../backend-client.js';

export function renderTeacherHome() {
  const user     = getCurrentUser();
  const courses  = getCourses(user.backendConnected ? undefined : user.id);
  const sessions = getSessions().sort((a, b) => b.startedAt.localeCompare(a.startedAt));
  const active   = sessions.filter(s => s.status === 'Đang diễn ra');
  const totalSv  = courses.reduce((a, c) => a + c.studentCount, 0);

  const content = `
<div class="page-head">
  <div>
    <div class="eyebrow">KHÔNG GIAN GIẢNG VIÊN</div>
    <h1 class="h1">Chào ${esc(user.name)}</h1>
    <p class="sub">Quản lý các lớp học phần, mở phiên học hoặc phiên thi và theo dõi tình hình tham gia của sinh viên.</p>
  </div>
  <div class="toolbar">
    ${btn('Xem báo cáo', 'teacher-reports', 'secondary')}
  </div>
</div>

<div class="grid grid-3" style="margin-bottom:18px">
  <div class="card metric">
    <div class="value">${courses.length}</div>
    <div class="label">Lớp học phần đang phụ trách</div>
    <div class="hint">Các lớp được phân công cho tài khoản này</div>
  </div>
  <div class="card metric">
    <div class="value" id="teacher-active-count">${active.length}</div>
    <div class="label">Phiên đang diễn ra</div>
    <div class="hint">Tự động cập nhật khi kết nối Backend</div>
  </div>
  <div class="card metric">
    <div class="value">${totalSv}</div>
    <div class="label">Tổng lượt sinh viên thuộc lớp</div>
    <div class="hint">Một sinh viên có thể học nhiều lớp</div>
  </div>
</div>

${user.backendConnected ? `
<div class="card pad" style="margin-bottom:18px;border-left:4px solid var(--primary)">
  <div class="row between wrap" style="gap:10px;margin-bottom:10px">
    <div>
      <div class="eyebrow">GIÁM SÁT THỜI GIAN THỰC (BACKEND REST &amp; WEBSOCKET)</div>
      <h2 class="section-title">Các phiên được cấp quyền trên máy chủ</h2>
    </div>
    <div style="display:flex;gap:8px;align-items:center">
      <span id="teacher-ws-badge" class="badge b-blue">Đang nối WS…</span>
      <button type="button" id="btn-refresh-backend-sessions" class="btn secondary btn-sm">↻ Làm mới</button>
    </div>
  </div>
  <div id="backend-teacher-sessions-wrap">
    <div style="font-size:13px;color:var(--muted)">Đang tải danh sách phiên từ <code>/api/v1/teacher/sessions</code>…</div>
  </div>
  <div id="backend-session-events-drawer" style="margin-top:12px"></div>
</div>
` : ''}

<div class="row between wrap" style="margin-bottom:12px">
  <div>
    <h2 class="section-title">Lớp học phần của tôi</h2>
    <p class="section-sub">Chọn một lớp để xem sĩ số, mở phiên và quản lý buổi học.</p>
  </div>
  ${badge(courses.length + ' lớp phụ trách', 'b-green')}
</div>
<div class="grid grid-2">
  ${courses.map(c => teacherCourseCard(c)).join('')}
</div>

<div class="card pad" style="margin-top:18px">
  <div class="row between">
    <div>
      <h2 class="section-title">Các phiên gần đây</h2>
      <p class="section-sub">Tổng hợp từ các lớp bạn phụ trách.</p>
    </div>
    <button class="link-btn" data-route="teacher-reports">Xem tất cả →</button>
  </div>
  ${recentSessionsTable(sessions.slice(0, 5))}
</div>`;

  return renderShell(content, 'teacher-home');
}

function teacherCourseCard(c) {
  const s      = getActiveSession(c.id);
  const joined = s ? s.participants.filter(p => p.status !== 'absent').length : 0;
  const colors = { C001: '#6d8f7d', C002: '#8c9bba', C003: '#c69a69', C004: '#b07e82' };
  const color  = colors[c.id] || '#6d8f7d';

  return `
<article class="card course-card">
  <div class="course-strip" style="background:${color}"></div>
  <div class="course-top">
    <div>
      <div class="course-code">${esc(c.code)} · ${esc(c.id)}</div>
      <div class="course-name">${esc(c.name)}</div>
      <div class="course-meta">
        <span>${c.studentCount} sinh viên</span>
      </div>
    </div>
    ${s ? badge('Đang mở phiên', 'b-green') : badge('Chưa mở phiên', 'b-grey')}
  </div>
  ${s
    ? `<div class="live-banner">
        <div>
          <strong>${s.type === 'Phiên thi' ? 'Phiên thi' : 'Phiên học'} đang diễn ra</strong>
          <p>${esc(s.title)} · ${joined}/${c.studentCount} đã tham gia</p>
        </div>
        ${btn('Mở dashboard', 'view-session', 'soft', `data-id="${esc(s.id)}"`)}
       </div>`
    : `<div class="notice info">
        <span>ℹ</span>
        <span>Chưa có phiên nào đang mở. Bạn có thể mở phiên học hoặc phiên thi để điểm danh.</span>
       </div>`
  }
  <div class="course-actions">
    ${btn('Mở lớp', 'open-course', 'secondary', `data-id="${esc(c.id)}"`)}
    ${s
      ? btn('Xem phiên', 'view-session', 'soft', `data-id="${esc(s.id)}"`)
      : btn('Mở phiên mới', 'open-session-modal', 'primary', `data-id="${esc(c.id)}"`)
    }
  </div>
</article>`;
}

export function recentSessionsTable(rows) {
  if (!rows.length) {
    return `<div class="empty"><h3>Chưa có phiên nào</h3><p>Các phiên bạn mở sẽ xuất hiện tại đây.</p></div>`;
  }
  const { getCourse } = window.__edufocus_data || {};
  return `
<div class="table-wrap" style="margin-top:12px">
  <table class="table">
    <thead><tr>
      <th>Phiên</th><th>Lớp học phần</th><th>Loại</th>
      <th>Bắt đầu</th><th>Đã tham gia</th><th>Trạng thái</th><th></th>
    </tr></thead>
    <tbody>
      ${rows.map(s => {
        const { getCourse: gc, getRoster } = window.__edufocus_data || {};
        const db   = window.__edufocus_db;
        const c    = db ? db.courses.find(c2 => c2.id === s.courseId) : null;
        const pLen = s.participants ? s.participants.filter(p => p.status !== 'absent').length : 0;
        const tot  = s.participants ? s.participants.length : '—';
        return `
<tr>
  <td><strong>${esc(s.title)}</strong><div class="student-id">${esc(s.id)}</div></td>
  <td>${esc(c ? c.name : s.courseId)}</td>
  <td>${s.type === 'Phiên thi' ? 'Thi' : 'Học tập'}</td>
  <td>${s.startedLabel || formatDate(s.startedAt)}</td>
  <td>${pLen}/${tot}</td>
  <td>${badge(s.status, s.status === 'Đang diễn ra' ? 'b-green' : 'b-grey')}</td>
  <td><button class="link-btn" data-action="view-session" data-id="${esc(s.id)}">Xem dashboard →</button></td>
</tr>`;
      }).join('')}
    </tbody>
  </table>
</div>`;
}

export function initTeacherHome() {
  const user = getCurrentUser();
  if (!user || !user.backendConnected) return;

  let inspectedSessionId = null;

  async function loadBackendSessions() {
    const wrap = document.getElementById('backend-teacher-sessions-wrap');
    if (!wrap) return;
    try {
      const rows = await fetchTeacherSessions();
      if (!rows.length) {
        wrap.innerHTML = `<div class="notice info"><span>ℹ</span><span>Chưa có phiên nào được gán quyền cho giảng viên này trên Backend.</span></div>`;
        return;
      }
      const activeApiCount = rows.filter(r => r.status === 'ACTIVE').length;
      const metricEl = document.getElementById('teacher-active-count');
      if (metricEl) metricEl.textContent = String(activeApiCount);

      wrap.innerHTML = `
        <div class="table-wrap">
          <table class="table">
            <thead><tr>
              <th>Sinh viên</th><th>Loại phiên</th><th>Trạng thái</th>
              <th>Bắt đầu</th><th>Tổng sự kiện</th><th>Mức HIGH</th><th></th>
            </tr></thead>
            <tbody>
              ${rows.map(r => `
                <tr>
                  <td><strong>${esc(r.learner_display_name)}</strong><div class="student-id">${esc(r.session_id)}</div></td>
                  <td>${badge(r.session_type === 'EXAM' ? 'Phiên thi' : 'Phiên học', r.session_type === 'EXAM' ? 'b-purple' : 'b-blue')}</td>
                  <td>${badge(r.status, r.status === 'ACTIVE' ? 'b-green' : r.status === 'PAUSED' ? 'b-amber' : 'b-grey')}</td>
                  <td>${formatDate(r.started_at)}</td>
                  <td><strong>${r.event_count}</strong></td>
                  <td>${r.high_severity_count > 0 ? badge(String(r.high_severity_count), 'b-red') : '0'}</td>
                  <td style="white-space:nowrap">
                    <button type="button" class="link-btn btn-inspect-api-session" data-api-session="${esc(r.session_id)}" data-learner="${esc(r.learner_display_name)}">Xem &amp; duyệt sự kiện →</button>
                    ${r.status !== 'ENDED'
                      ? `<button type="button" class="btn danger btn-sm btn-end-api-session" style="margin-left:8px" data-api-session="${esc(r.session_id)}">Kết thúc</button>`
                      : ''}
                  </td>
                </tr>
              `).join('')}
            </tbody>
          </table>
        </div>`;

      wrap.querySelectorAll('.btn-inspect-api-session').forEach(b => {
        b.addEventListener('click', () => inspectSessionEvents(b.dataset.apiSession, b.dataset.learner));
      });
      wrap.querySelectorAll('.btn-end-api-session').forEach(b => {
        b.addEventListener('click', async () => {
          const sid = b.dataset.apiSession;
          b.disabled = true;
          try {
            await endBackendSession(sid);
            toast('Đã kết thúc phiên giám sát.');
            await loadBackendSessions();
          } catch (err) {
            toast(`Không kết thúc được phiên: ${err.message}`);
            b.disabled = false;
          }
        });
      });
    } catch (err) {
      wrap.innerHTML = `<div class="notice warn"><span>⚠</span><span>Không tải được danh sách phiên Backend: ${esc(err.message)}</span></div>`;
    }
  }

  async function inspectSessionEvents(backendSessionId, learnerName = '') {
    inspectedSessionId = backendSessionId;
    const drawer = document.getElementById('backend-session-events-drawer');
    if (!drawer) return;
    drawer.innerHTML = `<div style="font-size:12.5px;color:var(--muted)">Đang tải sự kiện phiên <code>${esc(backendSessionId)}</code>…</div>`;
    try {
      const events = await fetchSessionEvents(backendSessionId);
      if (!events.length) {
        drawer.innerHTML = `<div class="notice info"><span>ℹ</span><span>Phiên <code>${esc(backendSessionId)}</code> hiện chưa ghi nhận sự kiện nào.</span></div>`;
        return;
      }
      drawer.innerHTML = `
        <div style="border-top:1px solid #e3ebe4;padding-top:12px">
          <div class="row between wrap" style="margin-bottom:8px">
            <strong>Chi tiết sự kiện: ${esc(learnerName)} (<code>${esc(backendSessionId)}</code>)</strong>
            <span class="badge b-grey">${events.length} sự kiện</span>
          </div>
          <div class="table-wrap">
            <table class="table">
              <thead><tr>
                <th>Thời điểm</th><th>Sự kiện quan sát</th><th>Nguồn</th><th>Mức ưu tiên</th><th>Bằng chứng</th><th>Trạng thái duyệt</th><th></th>
              </tr></thead>
              <tbody>
                ${events.map(ev => `
                  <tr>
                    <td>${new Date(ev.occurred_at).toLocaleTimeString('vi-VN')}</td>
                    <td><strong>${esc(EVENT_LABELS_VI[ev.event_type] || ev.event_type)}</strong><div style="font-size:11.5px;color:var(--muted)">${esc(ev.message)}</div></td>
                    <td><code>${esc(ev.source)}</code></td>
                    <td>${badge(ev.severity, ev.severity === 'HIGH' ? 'b-red' : ev.severity === 'MEDIUM' ? 'b-amber' : 'b-blue')}</td>
                    <td>${ev.metadata?.evidence?.evidence_id
                      ? `<button type="button" class="link-btn btn-view-evidence" data-evidence-id="${esc(ev.metadata.evidence.evidence_id)}" data-session-id="${esc(backendSessionId)}">Xem ảnh</button>`
                      : '<span class="muted small">Không có</span>'}</td>
                    <td>${ev.is_reviewed ? badge('Đã xem xét', 'b-green') : badge('Chưa xem', 'b-amber')}</td>
                    <td>
                      <button type="button" class="btn secondary btn-sm btn-toggle-review"
                              data-ev-id="${esc(ev.event_id)}"
                              data-next-rev="${ev.is_reviewed ? 'false' : 'true'}">
                        ${ev.is_reviewed ? 'Bỏ đánh dấu' : '✓ Đánh dấu đã xem'}
                      </button>
                    </td>
                  </tr>
                `).join('')}
              </tbody>
            </table>
          </div>
        </div>`;

        drawer.querySelectorAll('.btn-view-evidence').forEach(button => {
          button.addEventListener('click', () => openEvidenceModal(
            button.dataset.sessionId,
            button.dataset.evidenceId,
          ));
        });

      drawer.querySelectorAll('.btn-toggle-review').forEach(btnEl => {
        btnEl.addEventListener('click', async () => {
          const evId = btnEl.dataset.evId;
          const nextState = btnEl.dataset.nextRev === 'true';
          btnEl.disabled = true;
          try {
            await markEventReviewed(backendSessionId, evId, nextState);
            toast(nextState ? 'Đã đánh dấu xem xét sự kiện.' : 'Đã hoàn tác trạng thái xem xét.');
            await inspectSessionEvents(backendSessionId, learnerName);
          } catch (err) {
            toast(`Lỗi cập nhật: ${err.message}`);
            btnEl.disabled = false;
          }

        });
      });
    } catch (err) {
      drawer.innerHTML = `<div class="notice warn"><span>⚠</span><span>Không đọc được sự kiện: ${esc(err.message)}</span></div>`;
    }
  }

  let active = true;
  document.getElementById('btn-refresh-backend-sessions')?.addEventListener('click', async () => {
    await loadBackendSessions();
    const remote = await fetchClassSessionsFromBackend();
    if (active && remote && upsertSyncedClassSessions(remote)) {
      import('../router.js').then(({ navigate }) => {
        if (active) navigate('teacher-home');
      });
    }
  });
  loadBackendSessions();
  fetchClassSessionsFromBackend().then(remote => {
    if (active && remote && upsertSyncedClassSessions(remote)) {
      import('../router.js').then(({ navigate }) => {
        if (active) navigate('teacher-home');
      });
    }
  });

  const wsBadge = document.getElementById('teacher-ws-badge');
  const disconnectWs = connectTeacherLiveSocket({
    onReady: () => {
      if (wsBadge) { wsBadge.textContent = '● WS LIVE'; wsBadge.className = 'badge b-green'; }
    },
    onEvent: (ev) => {
      loadBackendSessions();
      if (inspectedSessionId && ev && ev.session_id === inspectedSessionId) {
        inspectSessionEvents(inspectedSessionId);
      }
    },
    onAlert: (ev) => {
      const label = (ev && (EVENT_LABELS_VI[ev.event_type] || ev.event_type)) || 'Tín hiệu mới';
      toast(`Tín hiệu cần xem xét: ${label}`);
    },
    onSessionEnded: () => {
      loadBackendSessions();
    },
    onClose: () => {
      if (wsBadge) { wsBadge.textContent = 'WS ngắt'; wsBadge.className = 'badge b-amber'; }
    },
  });

  window.__edufocus_teacher_cleanup = () => {
    active = false;
    disconnectWs();
  };
}

async function openEvidenceModal(sessionId, evidenceId) {
  const modalRoot = document.getElementById('modal-root');
  if (!modalRoot) return;
  modalRoot.innerHTML = `
    <div class="overlay" id="evidence-overlay">
      <div class="modal" role="dialog" aria-modal="true" onclick="event.stopPropagation()">
        <h3>Ảnh bằng chứng</h3>
        <p>Ảnh webcam được chụp tại thời điểm hệ thống ghi nhận tín hiệu.</p>
        <div id="evidence-modal-content" style="min-height:180px;display:flex;align-items:center;justify-content:center">Đang tải ảnh…</div>
        <div class="modal-actions"><button class="btn secondary" id="close-evidence">Đóng</button></div>
      </div>
    </div>`;
  document.getElementById('evidence-overlay')?.addEventListener('click', event => {
    if (event.target.id === 'evidence-overlay') modalRoot.innerHTML = '';
  });
  document.getElementById('close-evidence')?.addEventListener('click', () => {
    modalRoot.innerHTML = '';
  });

  try {
    const blob = await fetchEventEvidence(sessionId, evidenceId);
    const url = URL.createObjectURL(blob);
    const content = document.getElementById('evidence-modal-content');
    if (content) {
      content.innerHTML = `<img src="${url}" alt="Ảnh bằng chứng webcam" style="max-width:100%;max-height:70vh;border-radius:12px">`;
    }
  } catch (err) {
    const content = document.getElementById('evidence-modal-content');
    if (content) content.innerHTML = `<div class="notice warn">${esc(err.message)}</div>`;
  }
}

