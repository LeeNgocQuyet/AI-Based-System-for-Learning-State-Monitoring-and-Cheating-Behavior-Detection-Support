# BÁO CÁO ĐÁNH GIÁ PRECISION / RECALL / F1 & FALSE POSITIVES (TASK T22)

- **Phân tập dữ liệu (`split`):** `tune_dev` (Chế độ chạy: `tune`)
- **Trạng thái kiểm chứng:** Đã đánh giá trên 1 clip có nhãn chuẩn thuộc tập 'tune_dev'.
- **Tiêu chuẩn khớp sự kiện (Event-level):** Cùng `event_type` và $\text{Temporal IoU} \ge 0.50$ (khớp 1-1).

---

## 1. Phương pháp gán nhãn & Kích thước mẫu

- **Cách gán nhãn (Annotation Protocol):**
  - Gán nhãn thủ công theo khoảng thời gian `[start_offset_ms, end_offset_ms]` trên video quay webcam/dataset công khai bằng công cụ ghi nhận mili-giây (`label_pilot_video.py` / `annotator.html`).
  - Phân tách rõ 2 nhóm nhãn: `ground_truth_events` (5 hành vi dương tính theo `event.schema.json`) và `negative_control_segments` (các đoạn âm tính khó dễ gây báo nhầm: nói chuyện, cúi đầu viết nháp, ánh sáng yếu, người đi ngang).
  - **Nguyên tắc chống rò rỉ dữ liệu:** Tuyệt đối chỉ chạy điều chỉnh ngưỡng trên tập `tune_dev` (`P01` + phân tập A); tập `final_test` (`P02–P04` + phân tập B) được khóa cứng cho báo cáo cuối.
- **Kích thước mẫu thực tế đã đánh giá:**
  - Số clip hợp lệ có đủ nhãn + tín hiệu AI: **1** (`['pilot_p01_one_take']`)
  - Số clip chưa có nhãn hoặc thiếu file tín hiệu AI (bị loại khỏi tính toán): **2** (`['eyeblink8_dev_01 (chua co trong file nhan)', 'talkingface_dev_01 (chua co trong file nhan)']`)
  - Mã người tham gia (`participant_id`): `['P01']`
  - Tổng thời lượng video đánh giá: **123.2 giây** (2.05 phút)
  - Tổng số sự kiện nhãn chuẩn (`Ground Truth`): **5** | Tổng đoạn kiểm soát âm tính: **3**

---

## 2. Cấu hình ngưỡng áp dụng (`RulesEngineV1`)

| Tham số / Hành vi | Giá trị ngưỡng | Ý nghĩa kỹ thuật |
| :--- | :---: | :--- |
| Hệ số làm mượt `ema_alpha` | `0.4` | Giảm nhiễu dao động frame-to-frame của EAR/MAR/Head Pose |
| Thời gian chịu mất landmarks `landmark_grace_sec` | `0.5s` | Giữ trạng thái khi mất mặt/landmarks thoáng qua |
| `EYES_CLOSED` | `EAR < 0.2` (thoát `> 0.25`), `onset = 3.0s` | Loại bỏ chớp mắt tự nhiên `200–500ms` |
| `MOUTH_OPEN` | `MAR > 0.6` (thoát `< 0.4`), `onset = 2.0s` | Phân biệt ngáp kéo dài với nói chuyện ngắt quãng |
| `HEAD_TURNED` | `|yaw| > 30.0°` hoặc `|pitch| > 25.0°`, `onset = 5.0s` | Phân biệt quay hẳn đầu với cúi nhẹ viết nháp |
| `FACE_NOT_DETECTED` | `face_count == 0`, `onset = 2.5s` | Tránh báo nhầm khi cúi nhặt đồ nhanh |
| `MULTIPLE_FACES` | `face_count > 1`, `onset = 2.5s` | Tránh báo nhầm khi có người đi ngang qua sau lưng |

---

## 3. Bảng Metrics theo từng loại Event

| Loại sự kiện (`event_type`) | GT | Pred | TP | FP | FN | Precision | Recall | F1-score | FP / phút | Độ trễ TB (ms) |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| `EYES_CLOSED` | 1 | 1 | 0 | 1 | 1 | 0.0000 | 0.0000 | 0.0000 | 0.49 | N/A |
| `MOUTH_OPEN` | 1 | 1 | 1 | 0 | 0 | 1.0000 | 1.0000 | 1.0000 | 0.00 | 176.0 |
| `HEAD_TURNED` | 1 | 0 | 0 | 0 | 1 | N/A | 0.0000 | 0.0000 | 0.00 | N/A |
| `FACE_NOT_DETECTED` | 1 | 2 | 1 | 1 | 0 | 0.5000 | 1.0000 | 0.6667 | 0.49 | -336.0 |
| `MULTIPLE_FACES` | 1 | 0 | 0 | 0 | 1 | N/A | 0.0000 | 0.0000 | 0.00 | N/A |
| **Tổng hợp (Micro / Macro F1)** | **5** | **4** | **2** | **2** | **3** | **0.5000** | **0.4000** | **0.4444** (Macro: 0.3333) | **0.97** | — |

---

## 4. Ma trận nhầm lẫn (Event-level Confusion Matrix)

| Nhãn thực tế \ Dự đoán | `EYES_CLOSED` | `MOUTH_OPEN` | `HEAD_TURNED` | `FACE_NOT_DETECTED` | `MULTIPLE_FACES` | `MISSED (FN)` |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: |
| **EYES_CLOSED** | 0 | 0 | 0 | 0 | 0 | 1 |
| **MOUTH_OPEN** | 0 | 1 | 0 | 0 | 0 | 0 |
| **HEAD_TURNED** | 0 | 0 | 0 | 0 | 0 | 1 |
| **FACE_NOT_DETECTED** | 0 | 0 | 0 | 1 | 0 | 0 |
| **MULTIPLE_FACES** | 0 | 0 | 0 | 0 | 0 | 1 |
| **NONE (Background)** | 1 | 0 | 0 | 1 | 0 | 0 |

### Phân rã False Positives theo bối cảnh âm tính

- **`NEG_LOOKING_DOWN`:** {'EYES_CLOSED': 1}
- **`NEG_LOW_LIGHT`:** {'FACE_NOT_DETECTED': 1}

---

## 5. Hạn chế của đánh giá (Limitations)

1. **Quy mô mẫu và đa dạng chủ thể còn hạn chế:** Dữ liệu pilot vòng 1 chủ yếu quay trong môi trường phòng cá nhân với số lượng người tham gia ít, chưa phản ánh đầy đủ sự khác biệt về hình dạng mắt, đeo kính dày, góc đặt webcam lệch hoặc bối cảnh phòng thi đông người.
2. **Độ tin cậy gán nhãn đơn người (Single-annotator bias):** Nhãn vòng 1 được gán thủ công bởi một thành viên nên ranh giới bắt đầu/kết thúc hành vi (`start_offset_ms`, `end_offset_ms`) có thể sai lệch vài trăm mili-giây ở các chuyển động chậm (như cúi đầu dần hoặc ngáp).
3. **Phụ thuộc chất lượng đầu vào từ `ai-core`:** Khi ánh sáng quá yếu (`quality = degraded/unavailable`), sai số ước lượng `head_pose_deg` hoặc `EAR` của MediaPipe có thể lan truyền sang `RulesEngineV1`.
4. **Chưa bao gồm sự kiện trình duyệt (`TAB_HIDDEN`) trong đánh giá video:** Bộ test video chỉ đo 5 hành vi thị giác từ webcam; sự kiện chuyển tab (`source = "browser"`) được kiểm thử riêng qua luồng Frontend–Backend E2E.
5. **Phân biệt phạm vi tập `tune_dev` và `final_test`:** Kết quả chạy trên `tune_dev` chỉ dùng để tinh chỉnh ngưỡng (T22), không đại diện cho khả năng tổng quát hóa cuối cùng cho tới khi chạy đánh giá độc lập trên `final_test`.
