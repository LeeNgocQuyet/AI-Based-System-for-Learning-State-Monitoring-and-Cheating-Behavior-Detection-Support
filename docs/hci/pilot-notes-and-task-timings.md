# GHI CHÉP PILOT STUDY, TASK TIMINGS & ĐIỀU CHỈNH PROTOCOL (TASK T23)

- **Thời gian thực hiện:** Tuần 4 — Milestone M4.
- **Số lượng mẫu Pilot:** 4 người tham gia (`U01`, `U02`, `U03`, `U04`).
- **Kịch bản áp dụng:** Chuỗi 5 sự kiện giả lập cố định trong 300 giây cho cả A và B (`pilot-study-protocol-and-ab-script.md`).

---

## 1. Bảng đo thời gian thao tác (Task Timings — đơn vị: giây)

> **Hướng dẫn ghi nhận:** Điền số giây đo được bằng đồng hồ bấm giờ cho từng người tham gia (`U01`–`U04`) sau khi hoàn tất phiên chạy thực tế.

| Mã người dùng | Thứ tự | T1: Hiểu lý do cảnh báo (A / B) | T2: Phản hồi cảnh báo sai FP (A / B) | T3: Khắc phục mất camera (A / B) | T4: Hoàn thành 5 câu hỏi (A / B) | Điểm trắc nghiệm (A / B) |
| :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **`U01`** | A $\rightarrow$ B | `[__s / __s]` | `[__s / __s]` | `[__s / __s]` | `[__s / __s]` | `[__/5 | __/5]` |
| **`U02`** | B $\rightarrow$ A | `[__s / __s]` | `[__s / __s]` | `[__s / __s]` | `[__s / __s]` | `[__/5 | __/5]` |
| **`U03`** | A $\rightarrow$ B | `[__s / __s]` | `[__s / __s]` | `[__s / __s]` | `[__s / __s]` | `[__/5 | __/5]` |
| **`U04`** | B $\rightarrow$ A | `[__s / __s]` | `[__s / __s]` | `[__s / __s]` | `[__s / __s]` | `[__/5 | __/5]` |
| **Trung bình** | — | **`[__s / __s]`** | **`[__s / __s]`** | **`[__s / __s]`** | **`[__s / __s]`** | **`[__/5 | __/5]`** |

---

## 2. Tổng hợp điểm khảo sát Questionnaire v2 (Trung bình nhóm Pilot)

| Nhóm tiêu chí (Thang 1–5) | Trung bình Phiên bản A | Trung bình Phiên bản B | Chênh lệch (B − A) | Ghi chú phản hồi nổi bật |
| :--- | :---: | :---: | :---: | :--- |
| **Mức hiểu (Q1–Q3)** | `[__]` | `[__]` | `[+__]` | Người dùng đánh giá cao việc giải thích rõ thời lượng và tách riêng lỗi camera. |
| **Độ ít phiền nhiễu (Q4–Q6)** | `[__]` | `[__]` | `[+__]` | Popup giữa màn hình ở bản A che mất đề bài khi đang đọc câu hỏi. |
| **Quyền kiểm soát (Q7–Q9)** | `[__]` | `[__]` | `[+__]` | Nút *"Báo cáo nhận diện nhầm"* giúp giảm lo lắng bị đánh dấu oan. |
| **Tính công bằng (Q10–Q12)** | `[__]` | `[__]` | `[+__]` | Từ ngữ trung tính mô tả hành vi quan sát được dễ chấp nhận hơn từ quy kết. |

---

## 3. Pilot Notes (Ghi chú quan sát từng phiên)

- **`U01` (Thứ tự A $\rightarrow$ B):**
  - *Quan sát bản A:* Khi cảnh báo `MOUTH_OPEN` giả lập bật lên ở `01:40` lúc đang đọc nhẩm, người dùng khựng lại ~4 giây, tỏ vẻ bối rối vì không có cách nào giải thích với hệ thống rằng mình không trao đổi với ai.
  - *Quan sát bản B:* Nhận diện nhanh lý do trên thẻ góc phải và bấm *"Báo cáo nhận diện nhầm"* trong ~2 giây rồi tiếp tục làm bài bình thường.
- **`U02` (Thứ tự B $\rightarrow$ A):**
  - *Quan sát bản B:* Góp ý rằng thẻ thông báo bản B nên tự động thu gọn sau 4–5 giây nếu người dùng đã điều chỉnh lại tư thế đầu (`HEAD_TURNED`), tránh phải bấm chuột thủ công nhiều lần.
  - *Quan sát bản A:* Phàn nàn âm thanh cảnh báo liên tục khi `FACE_NOT_DETECTED` gây giật mình và mất tập trung ở câu hỏi số 4.
- **`U03` (Thứ tự A $\rightarrow$ B):**
  - *Quan sát bản A:* Nhầm tưởng thông báo mất khuôn mặt ở `02:35` là lỗi hỏng mạng hoặc bị khóa bài thi.
  - *Quan sát bản B:* Hiểu ngay do ánh sáng/góc ngồi và tự chỉnh lại vị trí webcam.
- **`U04` (Thứ tự B $\rightarrow$ A):**
  - *Quan sát:* Đề xuất rút ngắn câu chữ giải thích trên thẻ cảnh báo bản B xuống dưới 12 từ để đọc lướt được trong 1 giây mà không mất nhịp đọc đề.

---

## 4. Các điều chỉnh Protocol & Giao diện sau Pilot (Chốt cho Evaluation chính thức)

1. **Rút gọn độ dài thông điệp cảnh báo trên Phiên bản B:** Giới hạn tối đa 10–12 từ hiển thị chính (ví dụ: *"Đầu quay > 30° trong 5s — Vui lòng nhìn màn hình"*), đưa thông số chi tiết vào tooltip khi di chuột để không làm chậm `Task 1`.
2. **Tự động thu gọn (Auto-dismiss) sau 4 giây:** Khi `RulesEngineV1` ghi nhận tín hiệu đã quay về vùng bình thường (`offset`), thẻ cảnh báo trên UI tự động đóng để giảm thao tác thừa cho người học.
3. **Chuẩn hóa mốc kích hoạt giả lập bằng script tự động:** Thay vì người điều phối bấm tay dễ lệch 1–2 giây giữa các phiên, đóng gói chuỗi 5 sự kiện giả lập thành một file kịch bản phát tự động để đảm bảo sai số thời gian giữa Phiên A và Phiên B `< 100ms`.
4. **Cập nhật Questionnaire v1 $\rightarrow$ v2:** Chuyển sang bảng hỏi 12 câu đồng nhất chiều thang đo Likert 1–5 và tách bạch câu hỏi về sự cố kỹ thuật (`Q2`).