# PHIẾU ĐỒNG THUẬN & PROTOCOL USER STUDY AB/BA COUNTERBALANCED (TASK T27)

- **Đề tài:** Hệ thống giám sát trạng thái học tập và hỗ trợ phát hiện hành vi gian lận dựa trên AI (Nhóm 3 — HCI).
- **Người phụ trách:** Nguyễn Đức Huy.
- **Mục tiêu quy mô mẫu:** **20–24 người tham gia** (`U01` – `U24`), thiết kế lặp trong cùng chủ thể (Within-Subject) cân bằng thứ tự **AB / BA** kết hợp hoán đổi bộ đề **X / Y** (Latin Square).

---

## Phần A: Phiếu đồng thuận tham gia nghiên cứu (Informed Consent Form)

> **Lưu ý bảo mật:** Bản lưu ký tên thật (nếu thu bản giấy/Google Form) được lưu riêng ngoài repository GitHub. Trên GitHub chỉ lưu mã ẩn danh `U01` – `U24` kèm trạng thái xác nhận đồng thuận.

1. **Mục đích nghiên cứu:** Đánh giá mức độ dễ hiểu, sự công bằng, quyền kiểm soát và mức độ ít gây phiền nhiễu của hai thiết kế giao diện cảnh báo giám sát học tập (**Phiên bản A** và **Phiên bản B**).
2. **Quy trình tham gia (~25 phút):**
   - Thực hiện 2 phiên làm bài trắc nghiệm ngắn (mỗi phiên **5 phút**, gồm 5 câu hỏi kiến thức phổ thông) trên 2 phiên bản giao diện A và B.
   - Trả lời bảng hỏi đánh giá trải nghiệm (12 câu thang đo + 3 câu hỏi mở) và trao đổi phỏng vấn ngắn (~5 phút) sau khi hoàn tất 2 phiên.
3. **Bảo vệ dữ liệu & Quyền riêng tư:**
   - Toàn bộ dữ liệu đo thời gian, điểm khảo sát và ghi chú phỏng vấn được gán mã ẩn danh (`U01` – `U24`), **không** gắn với họ tên thật, mã sinh viên hay hình ảnh khuôn mặt.
   - Webcam chỉ dùng để mô phỏng ngữ cảnh giám sát trong phiên thử nghiệm; không lưu trữ hay công khai video cá nhân lên GitHub.
4. **Quyền tự nguyện rút lui:** Bạn tham gia hoàn toàn tự nguyện và có quyền tạm dừng hoặc rút khỏi buổi thử nghiệm bất cứ lúc nào mà không chịu bất kỳ ảnh hưởng nào.
5. **Xác nhận của người tham gia:**
   - **Mã ẩn danh được cấp:** `U__`
   - **Tôi đã đọc, hiểu rõ mục đích nghiên cứu và đồng ý tham gia:** `[ ] Có (Consent Confirmed)` / `[ ] Không`
   - **Ngày thực hiện:** `____/12/2026`

---

## Phần B: Đảm bảo điều kiện và nhiệm vụ A/B giống nhau tuyệt đối

### 1. Sơ đồ phân nhóm cân bằng 4 tổ hợp (AB/BA × Bộ đề X/Y)
Để triệt tiêu đồng thời **hiệu ứng thứ tự (Order Effect)** và **chênh lệch độ khó bộ câu hỏi**, người tham gia được phân xoay vòng đều vào 4 tổ hợp:

| Nhóm phân bổ | Mã người tham gia | Phiên 1 (5 phút) | Nghỉ | Phiên 2 (5 phút) |
| :---: | :--- | :--- | :---: | :--- |
| **Tổ hợp 1** | `U01, U05, U09, U13, U17, U21` | **Bản A** + Bộ đề **X** | 2 phút | **Bản B** + Bộ đề **Y** |
| **Tổ hợp 2** | `U02, U06, U10, U14, U18, U22` | **Bản B** + Bộ đề **X** | 2 phút | **Bản A** + Bộ đề **Y** |
| **Tổ hợp 3** | `U03, U07, U11, U15, U19, U23` | **Bản A** + Bộ đề **Y** | 2 phút | **Bản B** + Bộ đề **X** |
| **Tổ hợp 4** | `U04, U08, U12, U16, U20, U24` | **Bản B** + Bộ đề **Y** | 2 phút | **Bản A** + Bộ đề **X** |

### 2. So sánh hai điều kiện giao diện A và B (Đã cập nhật theo Pilot T23)

| Thành phần giao diện | Phiên bản A (Baseline) | Phiên bản B (HCI-Designed — Sau chỉnh sửa Pilot T23) |
| :--- | :--- | :--- |
| **Ngôn ngữ cảnh báo** | Nhãn ngắn mang tính quy kết (*"Cảnh báo: Mở miệng"*, *"Cảnh báo: Quay đầu"*). | Ngôn ngữ quan sát trung tính, rút gọn **< 12 từ** (*"Đầu quay > 30° trong 5s — Vui lòng nhìn màn hình"*); chi tiết định lượng nằm ở tooltip. |
| **Lỗi kỹ thuật camera** | Gộp chung mất khuôn mặt/thiếu sáng vào cảnh báo hành vi. | Hiển thị banner trạng thái kỹ thuật riêng (*"Tín hiệu camera tạm gián đoạn"*), tách biệt khỏi cảnh báo hành vi. |
| **Quyền kiểm soát** | Chỉ có nút đóng (`X`). | Có nút **"Đã hiểu"** và nút **"Báo cáo nhận diện nhầm"** kèm chọn nhanh lý do (*Đọc nhẩm / Cúi viết nháp / Ánh sáng yếu*). |
| **Vị trí & thời gian hiện** | Hộp thoại giữa màn hình, giữ nguyên tới khi người dùng tự tắt. | Thẻ góc phải không che đề bài, **tự động thu gọn sau 4 giây** khi tín hiệu trở về bình thường. |

### 3. Kịch bản nhiệm vụ & 5 sự kiện giả lập cố định (Giống nhau 100% ở cả 2 phiên)
Cả Phiên 1 và Phiên 2 đều dùng chung một laptop, webcam, ánh sáng phòng và phát lại **cùng một kịch bản 5 tình huống giả lập** theo đúng mốc giây:

| Mốc giây | Sự kiện kích hoạt | Tình huống thực tế & Nhiệm vụ người dùng | Chỉ số đo lường |
| :---: | :--- | :--- | :--- |
| **`00:45`** | `HEAD_TURNED` *(True Positive)* | Người dùng quay đầu nhìn sang bên trong 6s $\rightarrow$ Đọc hiểu lý do cảnh báo và điều chỉnh lại tư thế. | **`T1`**: Thời gian hiểu & phản ứng (giây) |
| **`01:40`** | `MOUTH_OPEN` *(False Positive)* | Cảnh báo kích hoạt đúng lúc người dùng đang đọc nhẩm đề bài $\rightarrow$ Xử lý thông báo nhận diện nhầm. | **`T2`**: Thời gian xử lý cảnh báo sai (giây) |
| **`02:35`** | `FACE_NOT_DETECTED` *(Technical)* | Giả lập che/giảm sáng webcam tạm thời $\rightarrow$ Nhận biết lỗi kỹ thuật và chỉnh lại góc ngồi/camera. | **`T3`**: Thời gian khắc phục lỗi kỹ thuật (giây) |
| **`03:30`** | `TAB_HIDDEN` *(Context Switch)* | Người dùng chuyển sang tab máy tính/nháp cho phép rồi quay lại tab bài thi. | Ghi nhận cảm nhận phiền nhiễu |
| **`04:15`** | `MULTIPLE_FACES` *(Background)* | Giả lập có người đi ngang qua phía sau trong khung hình. | Ghi nhận cảm nhận tổng hợp cuối phiên |
| **`00:00–05:00`** | Hoàn thành bài làm | Trả lời trọn vẹn 5 câu hỏi trắc nghiệm của bộ đề (`Set X` hoặc `Set Y`). | **`T4`**: Tổng thời gian làm bài & **Điểm (0–5)** |