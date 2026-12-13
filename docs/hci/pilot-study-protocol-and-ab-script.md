# PROTOCOL THỬ NGHIỆM PILOT HCI & KỊCH BẢN GIẢ LẬP A/B (TASK T23)

- **Đề tài:** Hệ thống giám sát trạng thái học tập và hỗ trợ phát hiện hành vi gian lận dựa trên AI (Nhóm 3 — HCI).
- **Người phụ trách:** Nguyễn Đức Huy.
- **Quy mô mẫu Pilot:** 3–5 người tham gia (`U01` – `U05`), thiết kế lặp trong cùng chủ thể (Within-Subject) có đảo thứ tự (Counterbalanced).

---

## 1. Quy tắc đạo đức & Chuẩn bị trước phiên thử nghiệm
1. **Đồng thuận tự nguyện:** Giải thích rõ mục đích thử nghiệm giao diện và thu thập chữ ký/xác nhận đồng thuận trước khi bật webcam.
2. **Ẩn danh dữ liệu:** Chỉ sử dụng mã `U01` – `U05` trong toàn bộ bảng ghi chép thời gian, khảo sát và báo cáo trên GitHub; không lưu họ tên thật hay video khuôn mặt vào repository.
3. **Đảo thứ tự điều kiện (Counterbalancing):**
   - Người tham gia lẻ (`U01`, `U03`, `U05`): Chạy **Phiên bản A $\rightarrow$ Phiên bản B**.
   - Người tham gia chẵn (`U02`, `U04`): Chạy **Phiên bản B $\rightarrow$ Phiên bản A**.

---

## 2. Định nghĩa hai phiên bản giao diện A/B

| Tiêu chí so sánh | Phiên bản A (Baseline — Cảnh báo thô) | Phiên bản B (HCI-Designed — Minh bạch & Kiểm soát) |
| :--- | :--- | :--- |
| **Nội dung thông báo** | Chỉ hiện nhãn ngắn gọn (ví dụ: *"Cảnh báo: Quay đầu"*, *"Phát hiện mở miệng"*). | Dùng ngôn ngữ quan sát trung tính kèm lý do định lượng (ví dụ: *"Góc đầu lệch > 30° trong 5.2 giây"*). |
| **Phân biệt lỗi kỹ thuật** | Gộp chung mất camera/thiếu sáng vào danh sách cảnh báo hành vi. | Hiển thị banner trạng thái kỹ thuật riêng (*"Tín hiệu camera tạm gián đoạn"*), không tính là vi phạm. |
| **Quyền kiểm soát của người học** | Chỉ có nút đóng thông báo (`X`). | Có nút **"Đã hiểu"** và nút **"Báo cáo nhận diện nhầm (False Positive)"** kèm chọn nhanh lý do (*Đang đọc nhẩm / Cúi viết nháp / Ánh sáng yếu*). |
| **Cách hiển thị** | Popup bật giữa màn hình kèm âm thanh báo hiệu liên tục. | Thẻ thông báo góc phải không che nội dung đề bài, tự thu gọn sau khi tín hiệu ổn định. |

---

## 3. Kịch bản kích hoạt cảnh báo giả lập cố định (Giống nhau 100% cho A và B)

Mỗi phiên kéo dài **5 phút (300 giây)** trong khi người tham gia làm một bài trắc nghiệm kiến thức phổ thông (5 câu hỏi). Để đảm bảo tính công bằng tuyệt đối khi so sánh A và B, hệ thống phát lại **cùng một chuỗi 5 tình huống giả lập** theo đúng mốc thời gian dưới đây:

| Mốc thời gian | Mã sự kiện giả lập | Tình huống mô phỏng | Mục tiêu đo lường HCI |
| :---: | :--- | :--- | :--- |
| **`00:45`** | `HEAD_TURNED` | Người tham gia được yêu cầu quay đầu nhìn sang bên cạnh trong 6 giây (tình huống **True Positive**). | Đo **Task 1**: Thời gian đọc và hiểu đúng lý do cảnh báo. |
| **`01:40`** | `MOUTH_OPEN` | Kích hoạt giả lập khi người tham gia đang đọc nhẩm đề bài (tình huống **False Positive** có chủ đích). | Đo **Task 2**: Thời gian xử lý/phản hồi cảnh báo sai; đánh giá **tính công bằng** và **quyền kiểm soát**. |
| **`02:35`** | `FACE_NOT_DETECTED` (`unavailable`) | Giả lập mất tín hiệu khuôn mặt do ánh sáng yếu / lệch khung hình. | Đo **Task 3**: Khả năng phân biệt lỗi kỹ thuật với hành vi vi phạm (**mức hiểu**). |
| **`03:30`** | `TAB_HIDDEN` | Người tham gia mở tab máy tính/tài liệu cho phép rồi quay lại tab làm bài. | Đánh giá **mức độ phiền nhiễu** khi chuyển đổi ngữ cảnh làm việc. |
| **`04:15`** | `MULTIPLE_FACES` | Giả lập có người đi ngang qua phía sau trong khung hình. | Đánh giá phản ứng tổng hợp và cảm nhận về sự giám sát cuối phiên. |

---

## 4. Quy trình thực hiện một phiên Pilot (25 phút / người)
1. **Phút 00–03:** Giới thiệu mục tiêu nghiên cứu, ký phiếu đồng thuận, hướng dẫn ngắn gọn cách làm bài.
2. **Phút 03–08:** Chạy **Phiên 1** (A hoặc B theo bảng đảo thứ tự) với kịch bản 5 phút cố định; người điều phối bấm giờ `Task Timings` và ghi chú hành vi (`Pilot Notes`).
3. **Phút 08–12:** Nghỉ giải lao 2 phút + trả lời nhanh cảm nhận sau Phiên 1.
4. **Phút 12–17:** Chạy **Phiên 2** (phiên bản còn lại) với cùng chuỗi 5 sự kiện giả lập (sử dụng bộ 5 câu hỏi trắc nghiệm tương đương độ khó).
5. **Phút 17–25:** Điền bảng hỏi **`Questionnaire v2`** và phỏng vấn ngắn 3 câu hỏi mở (Think-aloud hồi cứu).