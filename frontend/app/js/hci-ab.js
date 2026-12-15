/**
 * EduFocus — HCI A/B Alert Display & Automated 5-Minute Pilot Protocol (T23 / T25 / T27)
 *
 * Implements the two UI conditions defined in docs/hci/pilot-study-protocol-and-ab-script.md
 * along with the 4 post-pilot refinements in docs/hci/pilot-notes-and-task-timings.md:
 *  - Version A (Baseline): Center blocking popup + audio beep, terse label, merges technical
 *    errors into warnings, [×] dismiss only.
 *  - Version B (HCI-Designed): Non-blocking top-right card (<=12-word neutral summary +
 *    quantitative tooltip), separate technical status banner (not counted as violation),
 *    "Đã hiểu" + "Báo cáo nhận diện nhầm" quick reasons, 4s auto-dismiss, and reaction timer.
 */

import { esc } from './ui.js';

const MODE_KEY = 'edufocus-hci-mode';

const TECHNICAL_EVENTS = new Set([
  'FACE_NOT_DETECTED',
  'CAMERA_LOST',
  'CONNECTION_LOST',
]);

const ALERT_COPY = Object.freeze({
  HEAD_TURNED: {
    rawA: 'Cảnh báo: Quay đầu',
    shortB: 'Đầu lệch > 30° trong 5s — Vui lòng nhìn màn hình',
    detailB: 'Quan sát thấy góc đầu lệch trục > 30° kéo dài trên ngưỡng 5.0 giây. Đây là nhắc nhở hỗ trợ, không kết luận vi phạm.',
  },
  LOOK_AWAY_DETECTED: {
    rawA: 'Cảnh báo: Nhìn lệch màn hình',
    shortB: 'Đầu lệch > 30° trong 5s — Vui lòng nhìn màn hình',
    detailB: 'Quan sát thấy hướng nhìn lệch khỏi màn hình vượt ngưỡng thời gian cấu hình.',
  },
  MOUTH_OPEN: {
    rawA: 'Phát hiện mở miệng',
    shortB: 'Môi mở kéo dài > 2s — Tín hiệu quan sát tự động',
    detailB: 'Chỉ số mở miệng vượt ngưỡng trong > 2.0 giây. Nếu bạn đang đọc nhẩm đề bài, hãy bấm "Báo cáo nhận diện nhầm".',
  },
  YAWN_DETECTED: {
    rawA: 'Phát hiện mở miệng',
    shortB: 'Môi mở kéo dài > 2s — Tín hiệu quan sát tự động',
    detailB: 'Chỉ số mở miệng vượt ngưỡng trong > 2.0 giây. Nếu bạn đang đọc nhẩm đề bài, hãy bấm "Báo cáo nhận diện nhầm".',
  },
  EYES_CLOSED: {
    rawA: 'Cảnh báo: Nhắm mắt lâu',
    shortB: 'Mắt nhắm > 3s — Vui lòng giữ tầm nhìn rõ',
    detailB: 'Chỉ số mở mắt EAR thấp hơn 0.20 trong >= 3.0 giây (đã loại bỏ chớp mắt tự nhiên).',
  },
  EYES_CLOSED_LONG: {
    rawA: 'Cảnh báo: Nhắm mắt lâu',
    shortB: 'Mắt nhắm > 3s — Vui lòng giữ tầm nhìn rõ',
    detailB: 'Chỉ số mở mắt EAR thấp hơn 0.20 trong >= 3.0 giây (đã loại bỏ chớp mắt tự nhiên).',
  },
  FACE_NOT_DETECTED: {
    rawA: 'Cảnh báo: Không thấy khuôn mặt!',
    shortB: 'Tín hiệu khuôn mặt tạm gián đoạn (Ánh sáng / Góc camera)',
    detailB: 'Trạng thái kỹ thuật: không phát hiện landmarks khuôn mặt trong 2.5 giây. Không tính là hành vi vi phạm.',
  },
  CAMERA_LOST: {
    rawA: 'Cảnh báo: Mất camera!',
    shortB: 'Kết nối thiết bị camera tạm gián đoạn',
    detailB: 'Trạng thái kỹ thuật: trình duyệt mất luồng video từ webcam. Không tính là hành vi vi phạm.',
  },
  CONNECTION_LOST: {
    rawA: 'Cảnh báo: Mất kết nối!',
    shortB: 'Kết nối mạng tạm gián đoạn — Đang tự đồng bộ lại',
    detailB: 'Trạng thái kỹ thuật: gián đoạn kết nối máy chủ, sự kiện được lưu tạm an toàn.',
  },
  TAB_HIDDEN: {
    rawA: 'Cảnh báo: Rời khỏi tab làm bài!',
    shortB: 'Trang làm bài vừa ẩn — Đã ghi nhận ngữ cảnh',
    detailB: 'Page Visibility API ghi nhận cửa sổ hoặc tab tạm ẩn, không suy diễn nội dung bạn vừa xem.',
  },
  MULTIPLE_FACES: {
    rawA: 'Cảnh báo: Nhiều người trong khung hình!',
    shortB: 'Ghi nhận > 1 khuôn mặt trong khung hình (> 2.5s)',
    detailB: 'Nếu chỉ có người đi ngang qua phía sau, bạn có thể gắn nhãn phản hồi để giảng viên đối chiếu.',
  },
  MULTIPLE_FACES_DETECTED: {
    rawA: 'Cảnh báo: Nhiều người trong khung hình!',
    shortB: 'Ghi nhận > 1 khuôn mặt trong khung hình (> 2.5s)',
    detailB: 'Nếu chỉ có người đi ngang qua phía sau, bạn có thể gắn nhãn phản hồi để giảng viên đối chiếu.',
  },
  PHONE_DETECTED: {
    rawA: 'Cảnh báo: Phát hiện điện thoại!',
    shortB: 'Vật thể giống điện thoại trong khung hình — Hỗ trợ xem xét',
    detailB: 'Mô hình nhận diện vật thể ghi nhận vật thể giống điện thoại. Tín hiệu được gửi kèm ảnh chụp để giảng viên kiểm tra ngữ cảnh.',
  },
});

export const PILOT_5MIN_SCRIPT = Object.freeze([
  { atSec: 45,  code: 'HEAD_TURNED',       taskTag: 'T1', note: '00:45 — True Positive (Quay đầu 6s)' },
  { atSec: 100, code: 'MOUTH_OPEN',        taskTag: 'T2', note: '01:40 — False Positive có chủ đích (Đang đọc nhẩm)' },
  { atSec: 155, code: 'FACE_NOT_DETECTED', taskTag: 'T3', note: '02:35 — Sự cố kỹ thuật / Thiếu sáng (unavailable)' },
  { atSec: 210, code: 'TAB_HIDDEN',        taskTag: 'CTX', note: '03:30 — Chuyển tab tài liệu cho phép' },
  { atSec: 255, code: 'MULTIPLE_FACES',    taskTag: 'END', note: '04:15 — Người đi ngang qua phía sau' },
]);

export const PILOT_QUIZ_QUESTIONS = Object.freeze([
  {
    q: 'Câu 1/5: Trong thiết kế giao diện người–máy (HCI), nguyên tắc "Visibility of system status" của Nielsen nhấn mạnh điều gì?',
    options: [
      'Hệ thống luôn thông báo rõ trạng thái đang diễn ra bằng phản hồi hợp lý, kịp thời',
      'Ẩn toàn bộ thông báo kỹ thuật để màn hình trống tối đa',
      'Tự động khóa thao tác người dùng khi có cảnh báo',
    ],
    answer: 0,
  },
  {
    q: 'Câu 2/5: Khi trình duyệt kích hoạt sự kiện Page Visibility (document.hidden = true), điều gì có thể khẳng định chắc chắn?',
    options: [
      'Người học đang mở tài liệu gian lận',
      'Tab hiện tại không hiển thị trên màn hình (chuyển tab hoặc thu nhỏ cửa sổ)',
      'Webcam đã bị rút khỏi máy tính',
    ],
    answer: 1,
  },
  {
    q: 'Câu 3/5: Thiết kế lặp trong cùng chủ thể có đảo thứ tự (Counterbalanced Within-Subject A→B / B→A) nhằm giảm sai số nào?',
    options: [
      'Hiệu ứng thứ tự và quen bài (Order / Learning effect)',
      'Độ trễ mạng WebSocket',
      'Dung lượng lưu trữ cơ sở dữ liệu',
    ],
    answer: 0,
  },
  {
    q: 'Câu 4/5: Vì sao cần tách riêng thông báo lỗi kỹ thuật (mất camera/thiếu sáng) khỏi cảnh báo hành vi?',
    options: [
      'Để tăng số lượng popup giữa màn hình',
      'Giúp người học hiểu đúng nguyên nhân để tự chỉnh thiết bị mà không lo bị quy kết oan',
      'Để tắt hoàn toàn bộ đếm thời gian làm bài',
    ],
    answer: 1,
  },
  {
    q: 'Câu 5/5: Bộ lọc trễ Hysteresis (ngưỡng kích hoạt khác ngưỡng hồi phục) trong Event Engine có tác dụng chính là gì?',
    options: [
      'Nén dung lượng video MP4',
      'Chống hiện tượng cảnh báo nhấp nháy liên tục quanh một ngưỡng đơn',
      'Thay thế xác thực mật khẩu người dùng',
    ],
    answer: 1,
  },
]);

export function getHciMode() {
  try {
    const saved = sessionStorage.getItem(MODE_KEY);
    if (saved === 'A' || saved === 'B') return saved;
  } catch (e) {}
  return 'B';
}

export function setHciMode(mode) {
  const clean = mode === 'A' ? 'A' : 'B';
  try { sessionStorage.setItem(MODE_KEY, clean); } catch (e) {}
  return clean;
}

function playBaselineBeep() {
  try {
    const AudioCtx = window.AudioContext || window.webkitAudioContext;
    if (!AudioCtx) return;
    const ctx = new AudioCtx();
    const osc = ctx.createOscillator();
    const gain = ctx.createGain();
    osc.type = 'square';
    osc.frequency.value = 880;
    gain.gain.value = 0.06;
    osc.connect(gain);
    gain.connect(ctx.destination);
    osc.start();
    setTimeout(() => {
      try { osc.stop(); ctx.close(); } catch (e) {}
    }, 280);
  } catch (e) {}
}

/**
 * Present an alert according to current HCI version ('A' or 'B') and measure user response time.
 */
export function presentHciAlert({
  eventType,
  durationMs = null,
  taskTag = null,
  onInteraction = null,
}) {
  const mode = getHciMode();
  const copy = ALERT_COPY[eventType] || {
    rawA: `Cảnh báo: ${eventType}`,
    shortB: `Ghi nhận tín hiệu ${eventType}`,
    detailB: 'Thông tin quan sát hỗ trợ giảng viên xem xét theo ngữ cảnh.',
  };
  const isTechnical = TECHNICAL_EVENTS.has(eventType);
  const shownAt = performance.now();
  let autoDismissTimer = null;

  let host = document.getElementById('hci-alert-host');
  if (!host) {
    host = document.createElement('div');
    host.id = 'hci-alert-host';
    document.body.appendChild(host);
  }

  function finish(action, reason = null) {
    if (autoDismissTimer) { clearTimeout(autoDismissTimer); autoDismissTimer = null; }
    const reactionSec = Number(((performance.now() - shownAt) / 1000).toFixed(2));
    host.innerHTML = '';
    if (typeof onInteraction === 'function') {
      onInteraction({ mode, eventType, taskTag, action, reason, reactionSec });
    }
  }

  if (mode === 'A') {
    playBaselineBeep();
    host.innerHTML = `
      <div style="position:fixed;inset:0;background:rgba(120,20,20,0.34);z-index:60;display:grid;place-items:center;padding:16px">
        <div class="card pad" role="alertdialog" aria-modal="true"
             style="max-width:400px;width:100%;border:2px solid #c94a4a;box-shadow:0 18px 42px rgba(0,0,0,0.28);text-align:center">
          <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:8px">
            <span class="badge b-red">CẢNH BÁO HỆ THỐNG (BẢN A)</span>
            <button id="hci-a-close" class="modal-close" aria-label="Đóng">×</button>
          </div>
          <div style="font-size:30px;margin:6px 0">⚠️</div>
          <h3 style="font-size:18px;color:#9e2a2b;margin-bottom:6px">${esc(copy.rawA)}</h3>
          <p style="font-size:12px;color:var(--muted)">Hệ thống vừa phát hiện bất thường trong phiên của bạn.</p>
        </div>
      </div>`;
    document.getElementById('hci-a-close')?.addEventListener('click', () => finish('dismiss_x'));
    return;
  }

  // Version B: Non-blocking top-right card; technical signals render as distinct status banner
  const durationNote = durationMs ? ` (${(durationMs / 1000).toFixed(1)}s)` : '';
  const borderCol = isTechnical ? '#3b82f6' : '#d7a458';
  const badgeHtml = isTechnical
    ? '<span class="badge b-blue">TRẠNG THÁI KỸ THUẬT · KHÔNG TÍNH VI PHẠM</span>'
    : '<span class="badge b-amber">TÍN HIỆU QUAN SÁT (BẢN B)</span>';

  host.innerHTML = `
    <aside role="status" aria-live="polite"
           title="${esc(copy.detailB)}"
           style="position:fixed;top:72px;right:18px;z-index:55;max-width:360px;width:calc(100vw - 36px);
                  background:#fff;border-left:5px solid ${borderCol};border-radius:14px;padding:14px 16px;
                  box-shadow:0 12px 30px rgba(25,43,33,0.16)">
      <div style="display:flex;justify-content:space-between;align-items:center;gap:8px;margin-bottom:6px">
        ${badgeHtml}
        <span style="font-size:11px;color:var(--muted)" title="${esc(copy.detailB)}">ⓘ Chi tiết</span>
      </div>
      <div style="font-weight:650;font-size:13.5px;line-height:1.4;margin-bottom:4px">
        ${esc(copy.shortB)}${esc(durationNote)}
      </div>
      <p style="font-size:12px;color:var(--muted);line-height:1.45;margin:0 0 10px 0">
        ${esc(copy.detailB)}
      </p>
      <div style="display:flex;gap:8px;flex-wrap:wrap;align-items:center">
        <button id="hci-b-ack" class="btn secondary btn-sm">${isTechnical ? 'Đã kiểm tra thiết bị' : 'Đã hiểu'}</button>
        ${!isTechnical ? `
          <select id="hci-b-fp-reason" class="input" style="width:auto;padding:4px 8px;font-size:12px;height:32px">
            <option value="">Báo nhận diện nhầm…</option>
            <option value="Đang đọc nhẩm">Đang đọc nhẩm</option>
            <option value="Cúi viết nháp">Cúi viết nháp</option>
            <option value="Ánh sáng yếu / Kính">Ánh sáng yếu / Kính</option>
            <option value="Người đi ngang qua">Người đi ngang qua</option>
          </select>
        ` : ''}
      </div>
    </aside>`;

  document.getElementById('hci-b-ack')?.addEventListener('click', () => finish('acknowledged'));
  const fpSelect = document.getElementById('hci-b-fp-reason');
  if (fpSelect) {
    fpSelect.addEventListener('change', () => {
      if (fpSelect.value) finish('reported_fp', fpSelect.value);
    });
  }

  if (!isTechnical) {
    autoDismissTimer = setTimeout(() => finish('auto_dismiss_4s'), 4000);
  }
}

export function clearHciAlert() {
  const host = document.getElementById('hci-alert-host');
  if (host) host.innerHTML = '';
}
