# EduFocus Frontend

Giao diện web SPA (Single Page Application) cho hệ thống **EduFocus** — hỗ trợ theo dõi trạng thái học tập và phát hiện hành vi gian lận trong phòng thi trực tuyến.

> **Phạm vi:** Toàn bộ code frontend nằm trong thư mục `frontend/app/`. Không có phụ thuộc backend trong bản này — hoạt động hoàn toàn với mock data.

---

## Khởi chạy

```bash
# Dùng npx serve (khuyến nghị, không cần cài thêm)
npx serve frontend/app

# Hoặc dùng Python 3
cd frontend/app
python -m http.server 8080

# Hoặc dùng Node.js http-server
npx http-server frontend/app -p 8080
```

Sau đó mở trình duyệt tại: **http://localhost:3000** (hoặc port tương ứng)

> ⚠️ **Lưu ý:** WebRTC (`getUserMedia`) chỉ hoạt động trên `localhost` hoặc HTTPS. Nếu mở bằng `file://` thì camera sẽ không hoạt động (nhưng các chức năng khác vẫn chạy).

---

## Tài khoản demo

| Vai trò     | Email                 | Mật khẩu  |
|-------------|----------------------|-----------|
| Giảng viên  | `teacher@demo.test`   | `12345678` |
| Sinh viên   | `student@demo.test`   | `12345678` |

> Nhấn **"Đặt lại dữ liệu demo"** trên màn hình đăng nhập để xóa localStorage và khôi phục trạng thái ban đầu.

---

## Luồng sử dụng

### Luồng giảng viên
1. Đăng nhập → Trang chủ giảng viên
2. Chọn lớp học phần → Nhấn **"Mở phiên mới"**
3. Chọn loại phiên (học / thi), nhập tên → Xác nhận
4. Vào **Dashboard phiên** → Nhấn **"Mô phỏng điểm danh"**
5. Xem camera wall, danh sách sinh viên, ảnh minh chứng
6. Nhấn tên sinh viên để xem chi tiết
7. Nhấn **"Kết thúc phiên"** khi xong

### Luồng sinh viên
1. Đăng nhập → Trang chủ sinh viên
2. Chọn lớp đang có phiên → Nhấn **"Tham gia"**
3. Trang chuẩn bị: Nhấn **"Bật camera"** (thực) → Kiểm tra → Nhấn **"Tham gia phiên"**
4. Màn hình phiên: Đồng hồ đếm giờ thực, xem sự kiện đã ghi nhận
5. Nhấn **"Rời phiên"** để kết thúc

---

## Tính năng

### Thực (browser APIs)
| Tính năng | API sử dụng |
|-----------|------------|
| Webcam thật | `navigator.mediaDevices.getUserMedia()` |
| Đồng hồ phiên | `setInterval` + `sessionStorage` |
| Ghi nhận chuyển tab | `document.visibilitychange` (Page Visibility API) |
| Lưu trạng thái đăng nhập | `sessionStorage` |
| Lưu dữ liệu phiên & sự kiện | `localStorage` |

### Mock (dữ liệu mô phỏng)
| Tính năng | Ghi chú |
|-----------|---------|
| Camera giảng viên xem sinh viên | Mock SVG frames (giao diện minh họa) |
| Trạng thái ổn định / cần xem xét / lỗi | Sinh ngẫu nhiên khi seed attendance |
| Phân tích AI | Chưa tích hợp — slot để gọi API sau |
| Truyền video peer-to-peer | Chưa có WebRTC P2P |

---

## Cấu trúc thư mục

```
frontend/app/
├── index.html              # Entry point SPA
├── css/
│   ├── variables.css       # CSS custom properties
│   ├── layout.css          # Topbar, sidebar, shell, grid
│   ├── components.css      # Button, card, badge, modal, toast…
│   ├── pages.css           # Màn hình cụ thể (auth, live, prepare…)
│   ├── camera.css          # Camera wall, mock frames, evidence
│   └── responsive.css      # Media queries
└── js/
    ├── main.js             # Entry point: router + event delegation
    ├── router.js           # SPA router với role guards
    ├── auth.js             # Đăng nhập / đăng ký / logout
    ├── data.js             # Mock DB + localStorage CRUD
    ├── camera.js           # WebRTC getUserMedia wrapper
    ├── events.js           # Page Visibility tracking
    ├── session.js          # Timer (setInterval) + pause/resume
    ├── ui.js               # Toast, modal, badge, helpers
    └── pages/
        ├── shell.js            # Header + sidebar (authenticated)
        ├── mock-camera.js      # Mock SVG camera frames
        ├── login.js
        ├── register.js
        ├── forgot.js
        ├── teacher-home.js
        ├── teacher-course.js
        ├── teacher-session.js  # Dashboard phiên
        ├── teacher-student.js  # Chi tiết sinh viên
        ├── teacher-reports.js
        ├── student-home.js
        ├── student-course.js
        ├── student-prepare.js  # Kiểm tra webcam
        ├── student-live.js     # Phiên đang diễn ra
        └── student-history.js
```

---

## Kiến trúc

- **Vanilla JS ES Modules** — không cần build step, không framework
- **SPA Router** — điều hướng bằng `navigate(route, params)`, lưu route vào `sessionStorage`
- **Event delegation** — một listener duy nhất tại `document` xử lý tất cả click
- **Page lifecycle** — mỗi route có `renderXxx()` → HTML string và `initXxx()` → DOM setup
- **Data layer** — `data.js` cung cấp tất cả CRUD functions; thay `localStorage` bằng `fetch()` để kết nối backend

---

## Giới hạn đã biết

| Giới hạn | Giải thích |
|---------|------------|
| Camera sinh viên trên dashboard giảng viên là giả | Cần WebRTC P2P / media server cho tính năng thật |
| Phân tích AI là mock | Cần tích hợp AI API và thay thế `seedAttendance()` |
| Không có real-time sync | Cần WebSocket để đồng bộ trạng thái thật giữa các tab/thiết bị |
| Dữ liệu mất khi reset localStorage | Dùng backend DB để persistent data thật |
| Không có HTTPS tự ký | Camera chỉ hoạt động trên localhost hoặc HTTPS server |

---

## Kết nối Backend API, WebSocket & Chế độ HCI A/B (T19 · T23 · T25)

- **Tự động kết nối Backend (`js/backend-client.js` + `js/api-contract.js`):**
  - Mặc định gọi tới `http://localhost:8000/api/v1` (có thể ghi đè qua `window.EDUFOCUS_API_BASE_URL`).
  - Hỗ trợ đăng nhập/đăng ký thật qua `/auth/login`, `/auth/register`, `/auth/refresh` (HttpOnly cookie) và `/auth/logout`; nếu chưa bật Backend, ứng dụng tự động chuyển sang chế độ `DEMO LOCAL`.
  - Trong phiên trực tiếp (`student-live.js`), trình duyệt tự gửi sự kiện `TAB_HIDDEN` (kèm `duration_ms`) và `CAMERA_LOST` lên `POST /sessions/{id}/events`, đồng thời mở kết nối WebSocket `/ws/sessions/{id}`.
  - Trên không gian giảng viên (`teacher-home.js`), hệ thống tải danh sách phiên từ `GET /teacher/sessions`, nghe luồng `/ws/teacher/live` và cho phép đánh dấu xem xét sự kiện qua `PATCH /sessions/{id}/events/{event_id}/review`.
- **So sánh giao diện A/B & Kịch bản Pilot HCI 5 phút (`js/hci-ab.js`):**
  - Tại màn hình phiên đang diễn ra, có thể chuyển đổi trực tiếp giữa **Bản A (Baseline — popup chặn giữa màn hình + âm báo)** và **Bản B (HCI — thẻ góc phải <= 12 từ, tự thu gọn sau 4s, tách riêng trạng thái kỹ thuật, nút Báo nhận diện nhầm)**.
  - Tích hợp sẵn bộ phát kịch bản 5 sự kiện cố định (`1×` chuẩn 300 giây hoặc `15×` chạy nhanh 20 giây) kèm 5 câu trắc nghiệm và đồng hồ đo tự động `T1`, `T2`, `T3`, `T4`.

---

*EduFocus Frontend — Vanilla JS ES Modules, không cần build step*
