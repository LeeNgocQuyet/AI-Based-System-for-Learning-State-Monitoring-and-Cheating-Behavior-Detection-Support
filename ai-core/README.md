# AI Core 2.0.0

**Phụ trách:** Quyết. **WBS hiện có:** T03, T07, T08, T15, T19, T21, T22, T29.

AI Core đọc webcam hoặc video cục bộ, dùng MediaPipe Face Landmarker pretrained để xuất tín hiệu mắt, miệng, hướng đầu và số mặt. Event Engine dùng các phép đo này để áp dụng luật theo thời gian.

## Cài đặt và chạy demo

Chạy từ thư mục gốc repository hoặc thư mục vừa giải nén gói demo. Môi trường đã kiểm chứng là Windows với Python 3.14.7. [Dependencies đã ghim phiên bản](requirements-t03.txt)

```powershell
py -3.14 -m venv .venv
$p = ".\.venv\Scripts\python.exe"
& $p -m pip install -r ai-core/requirements-t03.txt
& $p ai-core/raw_signals.py --version

$work = "ai-core/results/demo"
New-Item -ItemType Directory -Force $work | Out-Null
$model = "$work/face_landmarker.task"
curl.exe -fL https://storage.googleapis.com/mediapipe-models/face_landmarker/face_landmarker/float16/1/face_landmarker.task -o $model
Get-FileHash $model -Algorithm SHA256
```

Đối chiếu SHA-256 của model với `64184e229b263107bc2b804c6625db1341ff2bb731874b0bcc2fe6544e0bc9ff`. Dùng một thư mục đầu ra mới cho mỗi lượt chạy.

```powershell
& $p ai-core/raw_signals.py --video "duong-dan/video.mp4" --model $model --output "$work/video" --blendshapes
& $p ai-core/raw_signals.py --camera 0 --model $model --output "$work/webcam"
```

Video chạy đến hết file. Nhấn **Ctrl+C** để dừng webcam sau thao tác đọc hoặc phân tích đang chạy. Dùng `--max-frames 120` để thử một lượt hữu hạn. Có thể gắn mã phiên/nguồn cụ thể qua `--session-id` và `--source-id`, hoặc bật `--stdout` để phát trực tiếp từng bản ghi JSONL ra luồng chuẩn.

Gói ZIP có clip đen tổng hợp và log đầu ra đã chạy sẵn. Sau khi tải model, chạy lệnh dưới đây từ thư mục giải nén để tái tạo phép thử.

```powershell
& $p ai-core/raw_signals.py --video demo/blank.avi --model $model --output "$work/blank" --synthetic --blendshapes
```

Clip có 30 frame. Mỗi frame dự kiến cho `face_count=0`, `quality=degraded` và các phép đo theo mặt bằng `null`. Đối chiếu với `demo/blank-output/` và `demo/benchmark.json` trong ZIP. Để trình diễn có mặt, dùng webcam hoặc dựng clip có mặt, frame trống và ảnh xoay. [Hướng dẫn dựng clip T03](t03-report.md#chạy-lại-từ-thư-mục-gốc)

## Tích hợp hệ thống và đóng gói (T19 · T22 · T29)

- **Cầu nối trực tiếp sang Event Engine & Backend (`T19`):** `live_bridge.py` truyền từng bản ghi từ AI Core sang `RulesEngineV1`, ánh xạ sự kiện `0.1.0-draft` sang contract `EventIngest 1.0.0` (`AI_LEARNING` hoặc `AI_EXAM`) và gửi tới `POST /api/v1/sessions/{session_id}/events` (hỗ trợ `--dry-run` khi thử cục bộ và `--inner-lip-mar-preset` khớp thang đo môi trong).

Luồng webcam hiện có các rule nhắm mắt kéo dài/buồn ngủ, ngáp, gật/cúi đầu, lệch hướng, thiếu/multiple faces và điện thoại (chỉ phiên thi). Detector điện thoại dùng model ONNX YOLO11 nano COCO có sẵn tại `models/yolo11n.onnx`; kết quả là tín hiệu hỗ trợ xem xét, không chứng minh gian lận.

### Chạy AI cùng frontend

```powershell
& .ai-venv\Scripts\python.exe ai-core/download_models.py
$learning = python backend/scripts/issue_service_token.py --service ai-learning --minutes 240
$exam = python backend/scripts/issue_service_token.py --service ai-exam --minutes 240
& .ai-venv\Scripts\python.exe ai-core/ai_server.py `
  --face-model ai-core/models/face_landmarker.task `
  --object-model ai-core/models/yolo11n.onnx `
  --learning-token $learning `
  --exam-token $exam
python frontend/serve.py
```

Mở `http://localhost:8080`, đăng nhập sinh viên, bật camera và tham gia phiên. Frontend gửi frame tới `http://localhost:8010`; AI Core gửi event hợp lệ tới Backend và UI tự chụp frame khi cảnh báo.

```powershell
& $p ai-core/live_bridge.py --camera 0 --max-frames 150 --model $model --session-id "550e8400-e29b-41d4-a716-446655440000" --session-type LEARNING --inner-lip-mar-preset --dry-run --backend-events-out "$work/backend-events.jsonl"
```

- **Trích xuất hàng loạt cho bộ chấm đánh giá (`T22`):** `extract_t22_signals.py` xuất `<signals_dir>/<clip_id>.jsonl` kèm `extraction-manifest.json` khớp trực tiếp với `event-engine/evaluate_t22_report.py`.

```powershell
& $p ai-core/extract_t22_signals.py --clip "pilot_p01_one_take=duong-dan/p01.mp4" --model $model --signals-dir data/ai-signals --recover-low-light --overwrite
```

- **Đóng gói và kiểm chứng gói bàn giao (`T29`):** `package_demo.py` tự dựng `demo/blank.avi`, chạy kiểm tra JSON Schema Draft 2020-12, ghi `demo/benchmark.json` và tạo `ai-core-2.0.0-demo.zip`.

```powershell
& $p ai-core/package_demo.py --model $model --work-dir ai-core/results/t29-package --overwrite
```

## Đọc kết quả

| Tệp | Nội dung |
| --- | --- |
| `raw-signals.jsonl` | Một bản ghi cho mỗi frame xử lý hoặc lần đọc webcam thất bại. Dùng `sequence` và `offset_ms` để đối chiếu. |
| `failure-cases.jsonl` | Frame thiếu phép đo, lần thử phục hồi thiếu sáng và khoảng nhảy thời gian lớn. |
| `blendshapes.csv` | Điểm blink trái, blink phải và jaw open khi bật `--blendshapes`. |

[Schema raw signals](../shared/schemas/raw-signals.schema.json) · [Mẫu JSONL tổng hợp](../shared/examples/raw-signals.sample.jsonl) · [Phương pháp và giới hạn](method.md) · [Benchmark và cách tái tạo](raw-signals.md)

## Xử lý lỗi thường gặp

| Triệu chứng | Cách kiểm tra |
| --- | --- |
| Thiếu `mediapipe` hoặc `cv2` | Kiểm tra Python đang chạy thuộc `.venv` và cài lại từ tệp requirements. |
| Model hoặc video không mở được | Kiểm tra đường dẫn, SHA-256 của model và quyền đọc. Thử video MP4/AVI đọc được bằng OpenCV. |
| Camera không mở được | Kiểm tra quyền camera, đóng ứng dụng đang giữ camera và thử đúng index. |
| Webcam báo lỗi đọc liên tiếp | Xem các dòng `unavailable` trong log, kiểm tra kết nối camera rồi chạy lại với thư mục đầu ra mới. |
| Pose hoặc EAR/MAR là `null` | Kiểm tra `face_count` và log chẩn đoán. Thử đưa mặt vào giữa ảnh, tăng ánh sáng hoặc bật `--recover-low-light`. |
| Báo thư mục đầu ra đã tồn tại | Chọn đường dẫn mới cho `--output`. |
