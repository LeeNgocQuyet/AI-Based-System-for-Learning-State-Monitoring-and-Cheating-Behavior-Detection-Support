# BẢNG HỎI ĐÁNH GIÁ TRẢI NGHIỆM NGƯỜI DÙNG — QUESTIONNAIRE V2 (TASK T23)

- **Thang đo Likert 5 mức:** `1` = Hoàn toàn không đồng ý | `2` = Không đồng ý | `3` = Trung lập | `4` = Đồng ý | `5` = Hoàn toàn đồng ý.
- **Mã người tham gia:** `U0__` | **Thứ tự trải nghiệm:** `[ ] A -> B` / `[ ] B -> A`

---

## Phần 1: Đánh giá 4 khía cạnh cốt lõi (So sánh Phiên bản A và Phiên bản B)

| Mã | Nhóm tiêu chí | Nội dung câu hỏi | Điểm bản A (1–5) | Điểm bản B (1–5) |
| :---: | :--- | :--- | :---: | :---: |
| **Q1** | **Mức hiểu** *(Understandability)* | Khi cảnh báo xuất hiện, tôi hiểu ngay **hành vi cụ thể nào** (và kéo dài bao lâu) đã kích hoạt thông báo đó. | [ ] | [ ] |
| **Q2** | **Mức hiểu** *(Understandability)* | Tôi phân biệt rõ ràng giữa **sự cố kỹ thuật của camera/ánh sáng** với **cảnh báo hành vi cá nhân**. | [ ] | [ ] |
| **Q3** | **Mức hiểu** *(Understandability)* | Các giải thích trên giao diện đủ rõ ràng để tôi biết cần điều chỉnh tư thế/thao tác gì tiếp theo. | [ ] | [ ] |
| **Q4** | **Độ phiền** *(Annoyance)* | Cách hiển thị cảnh báo **không làm che khuất nội dung** hoặc cắt ngang mạch suy nghĩ khi tôi đang làm bài. *(Điểm cao = ít phiền hơn)* | [ ] | [ ] |
| **Q5** | **Độ phiền** *(Annoyance)* | Tần suất và thời lượng tồn tại của thông báo ở mức chấp nhận được, không gây căng thẳng hay ức chế. | [ ] | [ ] |
| **Q6** | **Độ phiền** *(Annoyance)* | Tôi vẫn giữ được sự tập trung vào bài kiểm tra mặc dù có hệ thống giám sát chạy nền. | [ ] | [ ] |
| **Q7** | **Kiểm soát** *(Control)* | Khi hệ thống nhận diện nhầm (ví dụ: đọc nhẩm đề bài bị báo mở miệng), tôi có **công cụ phản hồi/đính chính** kịp thời. | [ ] | [ ] |
| **Q8** | **Kiểm soát** *(Control)* | Tôi cảm thấy mình **chủ động kiểm soát được trạng thái phiên học** thay vì bị hệ thống áp đặt thụ động. | [ ] | [ ] |
| **Q9** | **Kiểm soát** *(Control)* | Thao tác xác nhận hoặc báo lỗi nhận diện diễn ra nhanh gọn, không tốn nhiều bước. | [ ] | [ ] |
| **Q10** | **Công bằng** *(Fairness)* | Ngôn ngữ cảnh báo mang tính **khách quan, trung tính**, không quy kết hay xúc phạm người học là "gian lận". | [ ] | [ ] |
| **Q11** | **Công bằng** *(Fairness)* | Tôi tin tưởng rằng hệ thống đánh giá công bằng các hành vi tự nhiên (như cúi viết nháp, chớp mắt, đọc nhẩm). | [ ] | [ ] |
| **Q12** | **Công bằng** *(Fairness)* | Nếu kết quả ghi nhận của hệ thống được dùng để giám thị tham khảo, tôi cảm thấy quy trình này minh bạch và đáng tin cậy. | [ ] | [ ] |

---

## Phần 2: Lựa chọn ưu tiên & Câu hỏi mở
- **Q13 (Lựa chọn tổng thể):** Nếu phải sử dụng hệ thống trong một kỳ kiểm tra trực tuyến thực tế, bạn chọn phiên bản nào?
  - `[ ] Phiên bản A` | `[ ] Phiên bản B` | `[ ] Không có sự khác biệt`
- **Q14 (Tình huống gây ức chế nhất):** Trong 5 tình huống cảnh báo vừa trải qua, tình huống nào khiến bạn thấy thiếu công bằng hoặc khó chịu nhất? Vì sao?
- **Q15 (Đề xuất cải thiện):** Bạn muốn bổ sung hoặc thay đổi chi tiết nào trên thông báo cảnh báo để cảm thấy yên tâm và ít bị phân tâm hơn?

---

## Nhật ký cập nhật từ Questionnaire v1 sang Questionnaire v2
1. **Tách riêng câu hỏi về sự cố kỹ thuật (`Q2`):** Ở bản v1, câu hỏi về mức hiểu gộp chung mọi thông báo; qua thử nghiệm nháp, người dùng dễ nhầm lẫn thông báo mất camera (`FACE_NOT_DETECTED`) với cảnh báo hành vi nên bản v2 tách thành câu riêng.
2. **Đảo chiều thang đo ở nhóm Độ phiền (`Q4–Q6`):** Thống nhất toàn bộ 12 câu theo chiều tích cực (`5` = trải nghiệm tốt nhất / ít phiền nhất) để người trả lời không bị nhầm chiều điểm khi chấm song song cột A và cột B.
3. **Bổ sung câu hỏi về quyền đính chính cảnh báo sai (`Q7`):** Gắn trực tiếp với tình huống giả lập False Positive ở phút `01:40` để đo giá trị thực tế của nút *"Báo cáo nhận diện nhầm"* trên Phiên bản B.