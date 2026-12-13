# Integration Contract & Adapter Specification (T02)

Tài liệu này chốt cầu nối chuẩn giữa **Event Engine (`0.1.0-draft`)**, **Frontend (`EduFocus`)** và **Backend API (`1.0.0`)** mà không phá vỡ các bài test hiện tại của từng module.

## 1. Bảng ánh xạ Event Engine (`0.1.0-draft`) → Backend (`1.0.0`)

Endpoint chuyển đổi: `POST /api/v1/sessions/{session_id}/events/draft` (cài đặt tại `app/schemas/contract_adapter.py`).

| `event_type` (`0.1.0-draft`) | `event_type` (`1.0.0`) | `source` sau ánh xạ | Ghi chú |
|---|---|---|---|
| `EYES_CLOSED` | `EYES_CLOSED_LONG` | `AI_LEARNING` | Chỉ hợp lệ trong phiên `LEARNING` |
| `MOUTH_OPEN` | `YAWN_DETECTED` | `AI_LEARNING` | Chỉ hợp lệ trong phiên `LEARNING` |
| `HEAD_TURNED` | `LOOK_AWAY_DETECTED` | `AI_LEARNING` hoặc `AI_EXAM` | Tự chọn theo `session_type` của phiên |
| `FACE_NOT_DETECTED` | `FACE_NOT_DETECTED` | `AI_LEARNING` hoặc `AI_EXAM` | Tự chọn theo `session_type` của phiên |
| `MULTIPLE_FACES` | `MULTIPLE_FACES_DETECTED` | `AI_EXAM` | Chỉ hợp lệ trong phiên `EXAM` |
| `TAB_HIDDEN` | `TAB_HIDDEN` | `BROWSER` | Từ trình duyệt (Learner token) |

### Quy tắc chuyển đổi trường dữ liệu
- `event_id`: nếu là UUID hợp lệ thì giữ nguyên; nếu là chuỗi định danh khác thì băm tất định bằng `uuid5(NAMESPACE_URL, "group3-draft-event:" + event_id)` để đảm bảo idempotency (`200 OK` khi retry, `409 Conflict` khi đổi payload).
- `occurred_at`: lấy từ `started_at` (UTC).
- `metadata`: lưu lại `draft_schema_version`, `draft_event_type`, `draft_event_id`, `draft_source`, `source_id`, `is_synthetic`, `ended_at`, `start_offset_ms`, `end_offset_ms`, `evidence`.

## 2. Bảng ánh xạ Frontend (`frontend/app/js/api-contract.js`) ↔ Backend (`1.0.0`)

| Thành phần | Frontend Mock | Backend API `1.0.0` |
|---|---|---|
| Vai trò | `student` / `teacher` | `LEARNER` / `INSTRUCTOR` |
| Loại phiên | `learning` / `exam` | `LEARNING` / `EXAM` |
| Sự kiện tab ẩn | `tab_hidden` | `TAB_HIDDEN` (`source: "BROWSER"`) |
| Sự kiện mất camera | `camera_lost` | `CAMERA_LOST` (`source: "BROWSER"`) |
| WebSocket Learner | — | `/api/v1/ws/sessions/{session_id}?token=...` |
| WebSocket Teacher | — | `/api/v1/ws/teacher/live?token=...` |
