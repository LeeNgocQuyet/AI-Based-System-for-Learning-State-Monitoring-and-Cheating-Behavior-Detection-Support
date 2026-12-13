# QUY TRÌNH ĐÁNH GIÁ CHUẨN, MA TRẬN EDGE CASES & CHECKLIST E2E (TASK T20)

- **Phạm vi:** Hệ thống giám sát trạng thái học tập và hỗ trợ phát hiện hành vi gian lận dựa trên AI (Nhóm 3 — HCI).
- **Người phụ trách:** Nguyễn Đức Huy (Evaluation / Event Engine).
- **Liên kết Schema:** `shared/schemas/raw-signals.schema.json` và `shared/schemas/event.schema.json`.

---

## 1. Quy ước đơn vị đo lường (Frame-level vs. Event-level)

Hệ thống tách bạch rõ 2 tầng đánh giá để xác định lỗi nằm ở khâu trích xuất đặc trưng AI (`ai-core`) hay khâu tổng hợp luật thời gian (`event-engine`):

### 1.1. Tầng Frame-level (Đánh giá chất lượng tín hiệu thô từ `ai-core`)
- **Đơn vị cơ sở:** Từng khung hình / bản tin `raw-signals` theo mốc `sequence` (chuẩn hóa lưới thời gian $\Delta t = 100\text{ ms}$, tương đương $10\text{ FPS}$).
- **Chỉ số đo:**
  1. **Face Detection Precision / Recall:** Tỷ lệ nhận diện đúng số lượng khuôn mặt (`face_count == 0`, `1`, `> 1`) so với nhãn từng khung hình.
  2. **Signal Availability Rate:** Tỷ lệ khung hình có `quality == "ok"` so với `"degraded"` và `"unavailable"`.
  3. **Head Pose MAE (độ):** Sai số tuyệt đối trung bình của `yaw`, `pitch`, `roll` trên các bộ dữ liệu có nhãn góc chuẩn.
  4. **Frame-level Behavior Accuracy / F1 (tham chiếu):** Chiếu khoảng thời gian `ground_truth_events` và `predicted_events` xuống lưới $100\text{ ms}$ để đo độ phủ theo thời lượng giây.

### 1.2. Tầng Event-level (Đánh giá chính thức cho `RulesEngineV1` và báo cáo cuối)
- **Đơn vị cơ sở:** Một khoảng sự kiện hoàn chỉnh `[start_offset_ms, end_offset_ms]` có cùng `event_type` (`EYES_CLOSED`, `MOUTH_OPEN`, `HEAD_TURNED`, `FACE_NOT_DETECTED`, `MULTIPLE_FACES`, `TAB_HIDDEN`).
- **Quy tắc khớp sự kiện (Temporal Matching):**
  - Một sự kiện dự đoán $P = [s_p, e_p]$ được tính là **True Positive (TP)** với nhãn chuẩn $G = [s_g, e_g]$ khi thỏa mãn đồng thời:
    1. Cùng `event_type`.
    2. Độ chồng lấp thời gian $\text{Temporal IoU}(P, G) = \frac{\max(0, \min(e_p, e_g) - \max(s_p, s_g))}{\max(e_p, e_g) - \min(s_p, s_g)} \ge 0.50$.
    3. Mỗi nhãn chuẩn $G$ chỉ được khớp với tối đa 1 sự kiện dự đoán có IoU cao nhất (1-to-1 matching); các sự kiện thừa tính là **False Positive (FP)**.
- **Bộ chỉ số bắt buộc báo cáo:**
  - $\text{Precision} = \frac{TP}{TP + FP}$, $\quad \text{Recall} = \frac{TP}{TP + FN}$, $\quad F_1 = \frac{2 \cdot \text{Precision} \cdot \text{Recall}}{\text{Precision} + \text{Recall}}$.
  - **False Positive Rate theo thời gian ($\text{FP/min}$):** Số cảnh báo sai trên mỗi phút học bình thường / ca âm tính khó (mục tiêu $\le 0.5\text{ FP/min}$).
  - **Onset Detection Latency ($\Delta t_{\text{onset}}$):** Độ trễ từ lúc hành vi thực sự bắt đầu ($s_g$) đến thời điểm hệ thống xác nhận kích hoạt sự kiện ($s_p + \text{onset\_sec}$).

---

## 2. Quy tắc tách tập dữ liệu & Chống rò rỉ (Evaluation Split Policy)

> **Nguyên tắc bắt buộc:** Tuyệt đối **không** dùng chung cùng một video (`clip_id`) hoặc cùng một người tham gia (`participant_id`) cho cả việc điều chỉnh ngưỡng (Task T22) và báo cáo kết quả cuối cùng.

| Phân tập dữ liệu | Tỷ lệ | Thành phần dữ liệu | Mục đích sử dụng | Quyền chỉnh sửa ngưỡng |
| :--- | :---: | :--- | :--- | :--- |
| **`tune_dev`** (Tập phát triển & tinh chỉnh) | ~45% | Video pilot vòng 1 (`P01`) + Phân tập A của dataset công khai (`Eyeblink8_A`, `TalkingFace_A`) | Khảo sát phân phối EAR/MAR/Yaw, tối ưu `onset_sec`, `offset_sec`, `ema_alpha` ở Task T22 | **Được phép** chạy lặp nhiều vòng |
| **`final_test`** (Tập kiểm thử khóa cứng) | ~55% | Video quay độc lập từ các thành viên khác (`P02`, `P03`, `P04`) + Phân tập B của dataset công khai (`Eyeblink8_B`, `TalkingFace_B`) | Đánh giá khách quan hiệu năng cuối cùng của hệ thống cho báo cáo đồ án | **Cấm chỉnh sửa ngưỡng** sau khi chạy |

- **Kiểm soát kỹ thuật:** File `docs/evaluation/evaluation-split.json` khai báo tường minh danh sách từng tập, và module `event-engine/evaluator.py` tự động kiểm tra giao nhau (`set intersection`) trước khi chạy; nếu phát hiện trùng `clip_id` hoặc `participant_id` giữa 2 tập, chương trình sẽ dừng và báo lỗi ngay lập tức.

---

## 3. Ma trận Edge Cases (12 tình huống biên bắt buộc kiểm thử)

| Mã | Nhóm biên | Tình huống đầu vào (`raw-signals`) | Hành vi mong đợi của hệ thống | Cơ chế bảo vệ |
| :--- | :--- | :--- | :--- | :--- |
| **EC-01** | Nhiễu sinh lý mắt | Chớp mắt tự nhiên `200ms – 500ms` (`EAR < 0.20`) | Không sinh `EYES_CLOSED`; ghi log `SUPPRESSED_SHORT_DURATION` | Bộ lọc `onset_sec = 3.0s` + EMA |
| **EC-02** | Nhiễu giao tiếp | Nói chuyện / đọc nhẩm đề bài (miệng mở ngắt quãng `0.5s–0.8s`) | Không sinh `MOUTH_OPEN`; reset bộ đếm khi khép miệng | `onset_sec = 2.0s` + ngưỡng `MAR > 0.60` |
| **EC-03** | Tư thế học tập | Cúi đầu viết nháp bài (`pitch` `18°–24°`, `EAR` `~0.22`) | Không báo nhầm `HEAD_TURNED` hoặc `EYES_CLOSED` | Ngưỡng `pitch > 25°`, `EAR < 0.20` |
| **EC-04** | Nhiễu bối cảnh | Người đi ngang qua sau lưng trong `1.0s – 1.5s` (`face_count = 2`) | Không sinh `MULTIPLE_FACES` | Bộ lọc `onset_sec = 2.5s` |
| **EC-05** | Mất landmarks ngắn | Ánh sáng yếu / tay che mặt thoáng qua `0.3s` (`quality = unavailable`) | Giữ nguyên trạng thái tracker hiện tại, không làm đứt chuỗi | `landmark_grace_sec = 0.5s` |
| **EC-06** | Mất camera kéo dài | Mất tín hiệu camera `> 0.5s` khi đang ở trạng thái `ACTIVE` | Tự động chốt & xuất sự kiện đang mở trước khi reset | `TemporalRuleTracker.step()` grace timeout |
| **EC-07** | Dao động sát ngưỡng | Tín hiệu dao động quanh ngưỡng (ví dụ `EAR` nhảy `0.19 ↔ 0.21`) | Không đóng/mở sự kiện liên tục (chống nhấp nháy) | Vùng trễ Hysteresis (`0.20` vào / `0.25` thoát) |
| **EC-08** | Lặp cảnh báo dày | Hành vi tái diễn ngay sau khi vừa kết thúc `1s` | Chặn cảnh báo trùng lặp trong cửa sổ nghỉ `5s–8s` | Trạng thái `COOLDOWN` + log `SUPPRESSED_COOLDOWN` |
| **EC-09** | Rời khung hình nhanh | Cúi nhặt bút rơi dưới bàn mất mặt `1.5s` (`face_count = 0`) | Không sinh `FACE_NOT_DETECTED` | `onset_sec = 2.5s` |
| **EC-10** | Đeo kính / che 1 mắt | Một bên `eye_aspect_ratio_left = null`, bên phải vẫn có giá trị | Tính EAR theo bên còn lại, không crash engine | `_compute_avg_ear()` lọc giá trị `None` |
| **EC-11** | Sự kiện cuối video | Hành vi bắt đầu ở cuối phiên học và chưa kịp kết thúc khi hết luồng | Hàm `flush()` tự động đóng sự kiện hợp lệ | `RulesEngineV1.flush()` |
| **EC-12** | Chuyển tab trình duyệt | Sự kiện `source = "browser"`, `event_type = "TAB_HIDDEN"` từ Frontend | Đi thẳng qua Backend với `evidence: null`, không qua `RulesEngineV1` | Phân luồng theo `event.schema.json` |

---

## 4. Checklist kiểm thử tích hợp End-to-End (E2E Checklist)

### Chặng A — AI Core (`ai-core`) $\rightarrow$ Raw Signals Schema
- [ ] **A1:** Output JSON/JSONL từ `ai-core` vượt qua kiểm tra `raw-signals.schema.json` (không thừa trường, `timestamp` kết thúc bằng `Z`).
- [ ] **A2:** Khi không có mặt người hoặc tối đen, `quality` chuyển sang `"unavailable"` và toàn bộ trường trong `measurements` mang giá trị `null`.
- [ ] **A3:** Tốc độ xử lý đạt tối thiểu `10 FPS` ($\Delta t \le 100\text{ ms}$) trên cấu hình laptop tiêu chuẩn.

### Chặng B — AI Core $\rightarrow$ Event Engine (`event-engine`)
- [ ] **B1:** `RulesEngineV1` đọc trực tiếp file/stream JSONL của `ai-core` mà không cần chỉnh sửa định dạng trung gian.
- [ ] **B2:** Mọi sự kiện xuất ra đều pass `event.schema.json` (`severity: null`, `evidence` chỉ chứa `first_sequence` và `last_sequence`).
- [ ] **B3:** Mỗi sự kiện xuất ra (và mỗi ca nhiễu bị chặn) đều có bản ghi tương ứng trong `AlertReasonLogger` với ngôn ngữ quan sát trung tính (không chứa từ quy kết "gian lận" / "cheating").

### Chặng C — Event Engine & Browser $\rightarrow$ Backend (`backend`)
- [ ] **C1:** Backend nhận được cả 5 sự kiện từ webcam/video và sự kiện `TAB_HIDDEN` (`source: "browser"`, `evidence: null`) từ trình duyệt.
- [ ] **C2:** Khi gửi payload sai schema (thiếu trường hoặc sai kiểu), Backend từ chối với HTTP `400/422` và ghi log lỗi rõ ràng.
- [ ] **C3:** Độ trễ từ lúc `RulesEngineV1` xuất event đến lúc Backend lưu DB và đẩy qua WebSocket `< 300 ms`.

### Chặng D — Backend $\rightarrow$ Frontend UI (`frontend`) & Nguyên tắc HCI
- [ ] **D1:** Giao diện hiển thị cảnh báo đúng thời gian thực kèm lý do quan sát trung tính, cho phép người dùng/giám thị xác nhận hoặc bỏ qua cảnh báo.
- [ ] **D2:** Trạng thái mất kết nối camera (`quality: "unavailable"`) hiển thị thông báo kỹ thuật riêng trên UI, không báo nhầm thành hành vi vi phạm.
- [ ] **D3:** Toàn bộ luồng từ Webcam $\rightarrow$ AI $\rightarrow$ Event Engine $\rightarrow$ Backend $\rightarrow$ UI chạy liên tục `15 phút` không rò rỉ bộ nhớ hoặc sập tiến trình.