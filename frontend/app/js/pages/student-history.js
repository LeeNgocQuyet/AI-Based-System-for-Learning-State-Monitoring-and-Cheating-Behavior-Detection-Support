/**
 * EduFocus — Student History Page
 */

import { renderShell } from './shell.js';
import { getStudentSessions, getCourse } from '../data.js';
import { getCurrentUser } from '../auth.js';
import { esc, badge, btn, formatDate } from '../ui.js';
import { fetchLearnerSessions } from '../backend-client.js';

export function renderStudentHistory() {
  const user     = getCurrentUser();
  const sessions = getStudentSessions(user.id).sort((a, b) => b.startedAt.localeCompare(a.startedAt));

  const content = `
<div class="page-head">
  <div>
    <div class="eyebrow">LỊCH SỬ CỦA TÔI</div>
    <h1 class="h1">Lịch sử phiên tham gia</h1>
    <p class="sub">Danh sách các phiên học và phiên thi bạn đã tham gia.</p>
  </div>
</div>

${user.backendConnected ? `
<div class="card pad" style="margin-bottom:18px;border-left:4px solid var(--primary)">
  <div class="row between wrap" style="margin-bottom:10px">
    <div>
      <div class="eyebrow">DỮ LIỆU MÁY CHỦ (BACKEND API)</div>
      <h2 class="section-title">Các phiên giám sát của bạn</h2>
    </div>
  </div>
  <div id="backend-student-history-wrap" style="font-size:13px;color:var(--muted)">Đang tải lịch sử từ máy chủ…</div>
</div>
` : ''}

<div class="card pad">
  ${sessions.length
    ? `<div class="table-wrap">
        <table class="table">
          <thead><tr>
            <th>Phiên</th><th>Lớp học phần</th><th>Loại</th>
            <th>Thời gian</th><th>Trạng thái</th><th>Của tôi</th>
          </tr></thead>
          <tbody>
            ${sessions.map(s => {
              const c    = getCourse(s.courseId);
              const myP  = (s.participants || []).find(p => p.studentId === user.id);
              return `
<tr>
  <td><strong>${esc(s.title)}</strong><div class="student-id">${esc(s.id)}</div></td>
  <td>${esc(c ? c.name : s.courseId)}</td>
  <td>${s.type === 'Phiên thi' ? badge('Thi', 'b-purple') : badge('Học', 'b-blue')}</td>
  <td>${s.startedLabel || formatDate(s.startedAt)}</td>
  <td>${badge(s.status, s.status === 'Đang diễn ra' ? 'b-green' : 'b-grey')}</td>
  <td>${myP
    ? `<span class="status-chip ${statusCls(myP.status)}">${statusLabel(myP.status)}</span>`
    : badge('Không rõ', 'b-grey')}</td>
</tr>`;
            }).join('')}
          </tbody>
        </table>
      </div>`
    : `<div class="empty">
        <h3>Chưa có phiên nào</h3>
        <p>Các phiên học và phiên thi bạn tham gia sẽ xuất hiện tại đây.</p>
        ${btn('Về trang chủ', 'student-home', 'primary')}
      </div>`}
</div>

<div class="notice info" style="margin-top:18px">
  ⓘ Lịch sử này dựa trên dữ liệu mock trong bản demo. Sau khi tích hợp backend, dữ liệu sẽ được lấy từ máy chủ.
</div>`;

  return renderShell(content, 'student-history');
}

function statusCls(s)   { return { stable:'status-stable', attention:'status-attention', technical:'status-technical', absent:'status-absent', left:'status-absent' }[s] || 'status-absent'; }
function statusLabel(s) { return { stable:'Ổn định', attention:'Cần xem xét', technical:'Lỗi thiết bị', absent:'Chưa tham gia', left:'Đã rời phiên' }[s] || '—'; }

export async function initStudentHistory() {
  const user = getCurrentUser();
  const wrap = document.getElementById('backend-student-history-wrap');
  if (!user || !user.backendConnected || !wrap) return;
  try {
    const rows = await fetchLearnerSessions();
    if (!rows.length) {
      wrap.innerHTML = `<div class="notice info"><span>ℹ</span><span>Bạn chưa có phiên nào được ghi nhận trên máy chủ.</span></div>`;
      return;
    }
    wrap.innerHTML = `
      <div class="table-wrap">
        <table class="table">
          <thead><tr>
            <th>Mã phiên</th><th>Loại</th><th>Bắt đầu</th><th>Thời lượng</th><th>Trạng thái</th>
          </tr></thead>
          <tbody>
            ${rows.map(r => `
              <tr>
                <td><code>${esc(r.session_id)}</code></td>
                <td>${badge(r.session_type === 'EXAM' ? 'Phiên thi' : 'Phiên học', r.session_type === 'EXAM' ? 'b-purple' : 'b-blue')}</td>
                <td>${formatDate(r.started_at)}</td>
                <td>${r.duration_ms != null ? `${Math.round(r.duration_ms / 1000)}s` : '—'}</td>
                <td>${badge(r.status, r.status === 'ACTIVE' ? 'b-green' : r.status === 'PAUSED' ? 'b-amber' : 'b-grey')}</td>
              </tr>
            `).join('')}
          </tbody>
        </table>
      </div>`;
  } catch (err) {
    wrap.innerHTML = `<div class="notice warn"><span>⚠</span><span>Không tải được lịch sử: ${esc(err.message)}</span></div>`;
  }
}

