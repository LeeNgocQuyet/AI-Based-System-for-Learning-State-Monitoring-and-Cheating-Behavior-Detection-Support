# Phương pháp AI Core

## Tiền xử lý và trích xuất theo frame

OpenCV giải mã video hoặc đọc webcam và chuyển ảnh BGR sang RGB. MediaPipe Tasks Face Landmarker float16 v1 chạy ở chế độ VIDEO trên CPU. Mỗi frame nhận offset tăng dần. Với video, offset ưu tiên thời điểm do bộ giải mã cung cấp và dùng FPS danh định khi cần. Với webcam, offset dựa trên đồng hồ đơn điệu. Thời gian UTC được tính từ mốc bắt đầu ghi hình do người dùng cung cấp hoặc mốc bắt đầu lượt chạy.

Landmarks chuẩn hóa được đổi sang tọa độ pixel. EAR của từng mắt bằng trung bình hai khoảng cách giữa mí trên và dưới chia khoảng cách giữa hai khóe mắt. MAR dùng trung bình ba khoảng cách giữa môi trong trên và dưới chia khoảng cách giữa hai khóe môi trong. Khi bật chẩn đoán, CLI ghi thêm ba hệ số blendshape để đối chiếu với EAR và MAR.

Pose lấy phần xoay của ma trận biến đổi khuôn mặt sau khi chiếu về một ma trận xoay hợp lệ bằng SVD. Phân rã Euler theo quy ước `Rz(roll) @ Ry(yaw) @ Rx(pitch)` cho ba góc tính bằng độ trên đầu vào chưa lật. Mặc định số mặt lấy từ MediaPipe, tối đa theo `--max-faces`. Nếu bật YuNet, số mặt lấy từ các hộp phát hiện trên toàn ảnh. Các phép đo theo mặt cần đúng một bộ landmarks. Ở chế độ YuNet, còn cần đúng một hộp và tâm landmarks nằm trong hộp đó.

Khi bật `--recover-low-light`, frame tối có đủ biến thiên độ sáng và mất landmarks được làm sáng bằng gamma 0,5. Một lượt inference ở chế độ IMAGE thử lấy lại landmarks trên chính frame đó. CLI giữ offset gốc và ghi kết quả thử lại vào log chẩn đoán.

## Contract và lỗi nguồn

Mỗi bản ghi JSONL mang phiên, nguồn, số thứ tự, offset, timestamp UTC và chất lượng. `ok` biểu thị có đủ phép đo. `degraded` biểu thị frame đọc được nhưng thiếu ít nhất một phép đo. `unavailable` biểu thị lần đọc webcam thất bại và mọi phép đo là `null`. Lượt webcam kết thúc sau 10 lần đọc thất bại liên tiếp. Khoảng nhảy timestamp được giữ trong đầu ra nếu bộ giải mã báo được. CLI xuất contract `0.1.0-draft` và hỗ trợ truyền `--session-id`, `--source-id`, phát dòng trực tiếp qua `--stdout` hoặc callback trong bộ nhớ. Ngưỡng hành vi thuộc Event Engine; tầng cầu nối `live_bridge.py` tách riêng việc ánh xạ sự kiện từ `RulesEngineV1` sang API Backend theo từng chế độ phiên (`LEARNING` / `EXAM`). [Schema và quy ước tích hợp](../shared/schemas/README.md)

## Benchmark và giới hạn

| Phép đo | Kết quả tham chiếu | Phạm vi diễn giải |
| --- | --- | --- |
| T03 thông lượng | 50,32 FPS cho pipeline PoC 640 × 480 có ghi overlay | Một lượt đo CPU trên máy thử, dùng CLI PoC |
| T07 mắt | AUROC EAR 0,9997 trái và 0,9990 phải | Một clip Eyeblink8, đánh giá phân biệt theo frame |
| T07 miệng | MAR trung vị 0,1265 khi mở và 0,0029 khi khép | 24 frame gán nhãn thủ công từ một clip RAVDESS |
| T08 pose | MAE tương đối yaw 2,15°, pitch 4,67°, roll 3,13°. Có pose trên 276/353 frame | Ba chuỗi BIWI, đo so với frame mốc và tính MAE trên các frame có pose |
| T08 số mặt | YuNet khớp 180/180 frame clip ghép. Trên 17 frame thực tế với nhãn tiền cảnh, MediaPipe khớp 14/17 và YuNet khớp 10/17 | Detector chạy trên toàn ảnh, nên mặt hậu cảnh có thể ảnh hưởng kết quả |
| T21 thiếu sáng | Phục hồi 43 frame, từ 55/98 lên 98/98 frame có pose ở mức sáng mô phỏng 2% | Clip làm tối có kiểm soát. Điều kiện ánh sáng thật cần được đánh giá thêm |

[Thiết lập và kết quả T03](t03-report.md#kết-quả-chạy-cục-bộ) · [Thiết lập và kết quả T07–T21](raw-signals.md#kiểm-chứng)

Lượt kiểm tra T29 chạy CLI 2.0.0 trên clip dựng T03 ở 640 × 480, 30 FPS, có bật CSV blendshapes. CLI xử lý 240 frame trong 6,982 giây, tương đương 34,37 FPS tính cả khởi động tiến trình và tải model. Có pose ở 210 frame và log thiếu phép đo ở 30 frame trống. Gói demo kèm số đo chi tiết trong `demo/benchmark.json`.

Mặt nhỏ, che khuất, kính và góc quay lớn có thể làm mất landmarks. Mốc góc tuyệt đối còn phụ thuộc camera, quy ước trục và hệ mặt chuẩn. FPS webcam chịu ảnh hưởng của driver và thời gian chờ đọc. Khoảng nhảy thời gian dựa trên thông tin nguồn cung cấp. Kết quả hiện đánh giá phép đo quan sát được và độ phủ theo frame. Việc đánh giá sự kiện cần nhãn, ngưỡng và giao thức riêng.
