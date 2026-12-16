# BÁO CÁO PHÂN TÍCH KẾT QUẢ ĐÁNH GIÁ HCI & AI (TASK T28)

- **Đề tài:** Hệ thống giám sát trạng thái học tập và hỗ trợ phát hiện hành vi gian lận dựa trên AI (Nhóm 3 — HCI).
- **Người phụ trách:** Nguyễn Đức Huy (Evaluation / HCI).
- **Trạng thái dữ liệu User Study (T27):** UNDERPOWERED (N = 2 < 20): Quy mô mẫu thấp hơn mục tiêu 20–24 người; chỉ báo cáo xu hướng mô tả, không suy diễn khái quát hóa.
- **Trạng thái dữ liệu AI / Rules Engine (T22):** Đã có dữ liệu gán nhãn thực đo

---

## 1. Phân tích kết quả thực nghiệm HCI (AB/BA Counterbalanced User Study)

- **Quy mô mẫu hợp lệ (`Consent = Yes`):** `N = 2` (Mục tiêu thiết kế: `20–24` người; phân bổ thứ tự: `AB = 1`, `BA = 1`).
- **Thiết kế thực nghiệm:** Lặp trong cùng chủ thể (Within-Subject), cân bằng thứ tự AB/BA kết hợp hoán đổi bộ đề X/Y; cả hai phiên chạy trên cùng chuỗi 5 sự kiện giả lập cố định (`00:45 HEAD_TURNED`, `01:40 MOUTH_OPEN [FP]`, `02:35 FACE_NOT_DETECTED`, `03:30 TAB_HIDDEN`, `04:15 MULTIPLE_FACES`).

### 1.1. Bảng so sánh 4 tiêu chí trải nghiệm (Thang Likert 1–5, điểm cao = tốt hơn)

| Tiêu chí HCI | Câu hỏi | Bản A (Mean ± SD) | Bản B (Mean ± SD) | Chênh lệch (B − A) | Paired $t$ | $p$-value | Cohen's $d_z$ |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **Mức hiểu (Comprehension)** | `Q1, Q2, Q3` | 4.50 ± 0.71 | 4.50 ± 0.71 | **+0.00** | N/A | N/A | N/A |
| **Độ ít phiền (Low Annoyance)** | `Q4, Q5, Q6` | 4.50 ± 0.71 | 4.50 ± 0.71 | **+0.00** | N/A | N/A | N/A |
| **Quyền kiểm soát (Control)** | `Q7, Q8, Q9` | 4.50 ± 0.71 | 4.50 ± 0.71 | **+0.00** | N/A | N/A | N/A |
| **Tính công bằng (Fairness)** | `Q10, Q11, Q12` | 4.50 ± 0.71 | 4.50 ± 0.71 | **+0.00** | N/A | N/A | N/A |

### 1.2. Bảng thời gian thao tác & Kết quả bài làm (Task Timings & Quiz Score)

| Nhiệm vụ / Chỉ số | Bản A (Mean ± SD) | Bản B (Mean ± SD) | Chênh lệch (B − A) | Paired $t$ | $p$-value |
| :--- | :---: | :---: | :---: | :---: | :---: |
| T1: Hiểu lý do cảnh báo (s) | 4.50 ± 0.71 | 4.50 ± 0.71 | +0.00s | N/A | N/A |
| T2: Xử lý cảnh báo sai FP (s) | 4.50 ± 0.71 | 4.50 ± 0.71 | +0.00s | N/A | N/A |
| T3: Khắc phục lỗi camera (s) | 4.50 ± 0.71 | 4.50 ± 0.71 | +0.00s | N/A | N/A |
| T4: Hoàn thành 5 câu hỏi (s) | 4.50 ± 0.71 | 4.50 ± 0.71 | +0.00s | N/A | N/A |
| Điểm bài trắc nghiệm (0–5 điểm) | 4.50 ± 0.71 | 4.50 ± 0.71 | +0.00 | N/A | N/A |

- **Lựa chọn ưu tiên tổng thể (`Q13`):** Phiên bản B: **1** | Phiên bản A: **1** | Không khác biệt: **0**.

---

## 2. Phân tích kết quả kỹ thuật AI & Rules Engine v1

- **Phân tập đánh giá:** `tune_dev` | **Số clip hợp lệ:** `1` | **Tổng thời lượng:** `123.2s`.
- **Tổng hợp Event-level (Temporal IoU $\ge 0.50$):** Micro-Precision = `0.5000`, Micro-Recall = `0.4000`, Micro-F1 = `0.4444`, Tổng FP/phút = `0.97`.

| Loại sự kiện (`event_type`) | GT | Pred | TP | FP | FN | Precision | Recall | F1-score | FP / phút |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| `EYES_CLOSED` | 1 | 1 | 0 | 1 | 1 | 0.0000 | 0.0000 | 0.0000 | 0.49 |
| `MOUTH_OPEN` | 1 | 1 | 1 | 0 | 0 | 1.0000 | 1.0000 | 1.0000 | 0.00 |
| `HEAD_TURNED` | 1 | 0 | 0 | 0 | 1 | N/A | 0.0000 | 0.0000 | 0.00 |
| `FACE_NOT_DETECTED` | 1 | 2 | 1 | 1 | 0 | 0.5000 | 1.0000 | 0.6667 | 0.49 |
| `MULTIPLE_FACES` | 1 | 0 | 0 | 0 | 1 | N/A | 0.0000 | 0.0000 | 0.00 |

---

## 3. Biểu đồ trực quan hóa (Figures)

- Đã xuất biểu đồ: `docs/evaluation/figures/fig1_hci_4dimensions_ab.png`
- Đã xuất biểu đồ: `docs/evaluation/figures/fig2_hci_task_timings_ab.png`
- Đã xuất biểu đồ: `docs/evaluation/figures/fig3_ai_event_metrics.png`

---

## 4. Giới hạn suy diễn nhân quả & Hạn chế nghiên cứu (Limitations & Epistemic Guardrails)

> **Cam kết khoa học (Task T28):** Báo cáo tuân thủ nghiêm ngặt nguyên tắc **không suy diễn nhân quả vượt quá phạm vi thiết kế thực nghiệm và nguồn lực dữ liệu hiện có**:

1. **Không suy diễn hiệu quả ngăn chặn gian lận thực tế:** Thực nghiệm User Study đo lường phản ứng của người dùng trước các tình huống cảnh báo mô phỏng trong 5 phút làm bài trắc nghiệm kiến thức phổ thông. Kết quả cao hơn ở Bản B về *mức hiểu*, *quyền kiểm soát* và *tính công bằng* **không chứng minh** rằng hệ thống làm giảm tỷ lệ gian lận trong một kỳ thi thực tế có động cơ điểm số cao.
2. **Không suy diễn tác động học tập dài hạn:** Điểm bài trắc nghiệm ngắn hạn (`0–5` câu) chỉ đóng vai trò biến kiểm soát để đảm bảo người tham gia có thực hiện nhiệm vụ chính, **không** phản ánh sự cải thiện kết quả học tập hay khả năng ghi nhớ kiến thức.
3. **Giới hạn về cỡ mẫu và tính khái quát hóa:** Mục tiêu mẫu thiết kế là `20–24` sinh viên đại học. Nếu số mẫu thực tế thu thập được ít hơn `20`, các giá trị $p$-value chỉ mang tính tham khảo thăm dò; đồng thời mẫu sinh viên công nghệ không đại diện cho học sinh phổ thông, người lớn tuổi hoặc người dùng gặp khó khăn về thị giác/thao tác.
4. **Giới hạn về tính chân thực sinh thái (Ecological Validity):** Kịch bản 5 sự kiện giả lập cố định giúp đảm bảo tính công bằng tuyệt đối giữa điều kiện A và B, nhưng chưa tái hiện được sự biến thiên tự nhiên về ánh sáng, góc camera, tiếng ồn môi trường và áp lực thời gian của một buổi học/thi kéo dài 60–120 phút.
5. **Ranh giới giữa đánh giá giao diện và độ chính xác AI:** Trải nghiệm giao diện Bản B được đánh giá độc lập thông qua kịch bản kích hoạt chuẩn hóa; do đó, điểm hài lòng cao về UI **không thay thế** cho yêu cầu kiểm chứng Precision/Recall/F1 của mô hình `ai-core` trên tập `final_test` được gán nhãn đầy đủ.
