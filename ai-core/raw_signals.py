"""AI Core v2 CLI for extracting raw signals from local video or webcam."""

import argparse
from contextlib import ExitStack
import csv
from datetime import datetime, timedelta, timezone
import json
import math
from pathlib import Path
import signal
import sys
from threading import Event, Lock
from time import perf_counter
from uuid import uuid4

import cv2
import mediapipe as mp
import numpy as np

from t03_poc import frame_offset_ms, pose_angles


# Anatomical sides of the subject in the unmirrored input.
LEFT_EYE = (362, 385, 387, 263, 373, 380)
RIGHT_EYE = (33, 160, 158, 133, 153, 144)
INNER_LIPS = (78, 82, 13, 312, 308, 317, 14, 87)
BLENDSHAPES = ("eyeBlinkLeft", "eyeBlinkRight", "jawOpen")
EMPTY_MEASUREMENTS = dict.fromkeys((
    "face_count", "eye_aspect_ratio_left", "eye_aspect_ratio_right",
    "mouth_aspect_ratio", "head_pose_deg", "phone_detected", "phone_confidence",
))
MAX_CONSECUTIVE_READ_FAILURES = 10
LOW_LIGHT_LUT = np.rint(np.sqrt(np.arange(256) / 255) * 255).astype(np.uint8)
COCO_CLASSES = (
    "person", "bicycle", "car", "motorcycle", "airplane", "bus", "train", "truck",
    "boat", "traffic light", "fire hydrant", "stop sign", "parking meter", "bench",
    "bird", "cat", "dog", "horse", "sheep", "cow", "elephant", "bear", "zebra",
    "giraffe", "backpack", "umbrella", "handbag", "tie", "suitcase", "frisbee",
    "skis", "snowboard", "sports ball", "kite", "baseball bat", "baseball glove",
    "skateboard", "surfboard", "tennis racket", "bottle", "wine glass", "cup",
    "fork", "knife", "spoon", "bowl", "banana", "apple", "sandwich", "orange",
    "broccoli", "carrot", "hot dog", "pizza", "donut", "cake", "chair", "couch",
    "potted plant", "bed", "dining table", "toilet", "tv", "laptop", "mouse",
    "remote", "keyboard", "cell phone", "microwave", "oven", "toaster", "sink",
    "refrigerator", "book", "clock", "vase", "scissors", "teddy bear", "hair drier",
    "toothbrush",
)
PHONE_CLASS_ID = COCO_CLASSES.index("cell phone")


class PhoneDetector:
    """Detect the COCO `cell phone` class with the bundled YOLO ONNX model."""

    def __init__(self, model_path: Path, confidence_threshold: float = 0.28):
        if not model_path.is_file():
            raise ValueError(f"Object model does not exist: {model_path}")
        self.net = cv2.dnn.readNetFromONNX(str(model_path))
        self.confidence_threshold = confidence_threshold
        self.input_size = (640, 640)
        self._lock = Lock()

    def _letterbox(self, frame: np.ndarray) -> tuple[np.ndarray, float, float, float]:
        height, width = frame.shape[:2]
        target_w, target_h = self.input_size
        scale = min(target_w / width, target_h / height)
        new_w = max(1, round(width * scale))
        new_h = max(1, round(height * scale))
        resized = cv2.resize(frame, (new_w, new_h), interpolation=cv2.INTER_LINEAR)
        pad_w = (target_w - new_w) / 2
        pad_h = (target_h - new_h) / 2
        top = int(round(pad_h - 0.1))
        bottom = int(round(pad_h + 0.1))
        left = int(round(pad_w - 0.1))
        right = int(round(pad_w + 0.1))
        padded = cv2.copyMakeBorder(
            resized, top, bottom, left, right, cv2.BORDER_CONSTANT, value=(114, 114, 114)
        )
        if padded.shape[0] != target_h or padded.shape[1] != target_w:
            padded = cv2.resize(padded, (target_w, target_h), interpolation=cv2.INTER_LINEAR)
        return padded, scale, float(left), float(top)

    def detect(self, frame: np.ndarray) -> tuple[bool, float | None]:
        if not hasattr(self, "_lock") or self._lock is None:
            self._lock = Lock()
        letterboxed, scale, pad_x, pad_y = self._letterbox(frame)
        blob = cv2.dnn.blobFromImage(
            letterboxed,
            scalefactor=1 / 255,
            size=self.input_size,
            swapRB=True,
            crop=False,
        )
        with self._lock:
            self.net.setInput(blob)
            output = np.asarray(self.net.forward())
        if output.ndim != 3 or output.shape[0] != 1:
            raise RuntimeError(f"Unexpected object detector output shape: {output.shape}")

        if output.shape[1] == 84 and output.shape[2] == 8400:
            predictions = output[0].T
            raw_scores = predictions[:, 4:]
            # Ultralytics YOLO11/YOLOv8 ONNX exports already output probabilities in [0, 1].
            # Applying sigmoid again would turn background 0.0 into 0.50 and distort confidences.
            if float(np.min(raw_scores)) < 0.0 or float(np.max(raw_scores)) > 1.0:
                class_scores = 1 / (1 + np.exp(-np.clip(raw_scores, -60.0, 60.0)))
            else:
                class_scores = raw_scores
        elif output.shape[-1] >= 6:
            predictions = output[0]
            objectness = 1 / (1 + np.exp(-np.clip(predictions[:, 4], -60.0, 60.0)))
            class_probabilities = 1 / (1 + np.exp(-np.clip(predictions[:, 5:], -60.0, 60.0)))
            class_scores = class_probabilities * objectness[:, None]
        else:
            raise RuntimeError(f"Unexpected object detector output shape: {output.shape}")
        class_ids = np.argmax(class_scores, axis=1)
        confidences = class_scores[np.arange(len(predictions)), class_ids]
        phone_mask = (class_ids == PHONE_CLASS_ID) & (confidences >= self.confidence_threshold)
        if not np.any(phone_mask):
            return False, None

        phone_predictions = predictions[phone_mask]
        phone_confidences = confidences[phone_mask]
        boxes = []
        for cx, cy, box_width, box_height in phone_predictions[:, :4]:
            x = (cx - box_width / 2 - pad_x) / scale
            y = (cy - box_height / 2 - pad_y) / scale
            w = box_width / scale
            h = box_height / scale
            boxes.append([round(float(x)), round(float(y)), round(float(w)), round(float(h))])

        keep = cv2.dnn.NMSBoxes(
            boxes,
            phone_confidences.tolist(),
            self.confidence_threshold,
            0.45,
        )
        if len(keep) == 0:
            return False, None
        return True, float(np.max(phone_confidences[np.asarray(keep).reshape(-1)]))


def aspect_ratio(points, horizontal, vertical):
    width = np.linalg.norm(points[horizontal[0]] - points[horizontal[1]])
    if not math.isfinite(width) or width <= 0:
        return None
    height = sum(np.linalg.norm(points[top] - points[bottom]) for top, bottom in vertical)
    ratio = float(height / (len(vertical) * width))
    return ratio if math.isfinite(ratio) else None


def eye_ratio(points, indices):
    a, b, c, d, e, f = indices
    return aspect_ratio(points, (a, d), ((b, f), (c, e)))


def measure(result, width, height, detections=None):
    count = len(result.face_landmarks) if detections is None else len(detections)
    measurements = {**EMPTY_MEASUREMENTS, "face_count": count}
    if count != 1 or len(result.face_landmarks) != 1:
        return measurements, "degraded", False

    points = np.array([(point.x * width, point.y * height)
                       for point in result.face_landmarks[0]])
    if detections is not None:
        x, y, box_width, box_height = detections[0][:4]
        center_x, center_y = points.mean(axis=0)
        if not (x <= center_x <= x + box_width and y <= center_y <= y + box_height):
            return measurements, "degraded", False
    measurements["eye_aspect_ratio_left"] = eye_ratio(points, LEFT_EYE)
    measurements["eye_aspect_ratio_right"] = eye_ratio(points, RIGHT_EYE)
    a, b, c, d, e, f, g, h = INNER_LIPS
    measurements["mouth_aspect_ratio"] = aspect_ratio(points, (a, e), ((b, h), (c, g), (d, f)))
    if result.facial_transformation_matrixes:
        matrix = result.facial_transformation_matrixes[0]
        if np.isfinite(matrix).all() and np.linalg.matrix_rank(matrix[:3, :3]) == 3:
            pitch, yaw, roll = pose_angles(matrix)
            if all(map(math.isfinite, (yaw, pitch, roll))):
                measurements["head_pose_deg"] = {"yaw": yaw, "pitch": pitch, "roll": roll}
    quality = "ok" if all(value is not None for value in measurements.values()) else "degraded"
    return measurements, quality, True


def parse_args(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--version", action="version", version="AI Core 2.0.0")
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--video", type=Path)
    source.add_argument("--camera", type=int)
    parser.add_argument("--model", type=Path, required=True)
    parser.add_argument("--output", type=Path, help="New output directory (required unless --stdout is set)")
    parser.add_argument("--session-id", help="Session or clip identifier (defaults to a random hex UUID)")
    parser.add_argument("--source-id", help="Source identifier (defaults to 'webcam' or 'video')")
    parser.add_argument("--stdout", action="store_true", help="Stream each raw-signal JSON record to stdout")
    parser.add_argument("--max-frames", type=int)
    parser.add_argument("--max-faces", type=int, default=2)
    parser.add_argument("--yunet-model", type=Path, help="Optional YuNet ONNX for face count")
    parser.add_argument("--object-model", type=Path, help="Optional YOLO ONNX model for phone detection")
    parser.add_argument("--blendshapes", action="store_true", help="Write diagnostic CSV")
    parser.add_argument("--recover-low-light", action="store_true",
                        help="Retry dark frames with no detected landmarks")
    parser.add_argument("--synthetic", action="store_true", help="Mark a constructed fixture")
    parser.add_argument("--video-start-utc", help="Original video start as ISO 8601 UTC, ending in Z")
    args = parser.parse_args(argv)
    if args.output is None and not args.stdout:
        parser.error("--output is required unless --stdout is set")
    if args.blendshapes and args.output is None:
        parser.error("--blendshapes requires --output")
    if args.session_id is not None:
        args.session_id = args.session_id.strip()
        if not args.session_id:
            parser.error("--session-id must be non-empty")
    if args.source_id is not None:
        args.source_id = args.source_id.strip()
        if not args.source_id:
            parser.error("--source-id must be non-empty")
    if args.max_faces < 2:
        parser.error("--max-faces must be at least 2")
    if args.max_frames is not None and args.max_frames <= 0:
        parser.error("--max-frames must be positive")
    if not args.model.is_file() or (args.video is not None and not args.video.is_file()):
        parser.error("Model and video must be existing files")
    if args.yunet_model is not None and not args.yunet_model.is_file():
        parser.error("YuNet model must be an existing ONNX file")
    if args.object_model is not None and not args.object_model.is_file():
        parser.error("Object model must be an existing ONNX file")
    if args.video_start_utc is not None:
        try:
            if args.video is None or not args.video_start_utc.endswith("Z"):
                raise ValueError
            args.video_start_utc = datetime.fromisoformat(args.video_start_utc)
        except ValueError:
            parser.error("--video-start-utc requires a video and a valid timestamp ending in Z")
    return args


def run(args, stop, on_record=None):
    is_camera = args.camera is not None
    options = mp.tasks.vision.FaceLandmarkerOptions(
        base_options=mp.tasks.BaseOptions(model_asset_path=str(args.model)),
        running_mode=mp.tasks.vision.RunningMode.VIDEO,
        num_faces=args.max_faces,
        output_face_blendshapes=args.blendshapes,
        output_facial_transformation_matrixes=True,
    )
    capture = cv2.VideoCapture(args.camera if is_camera else str(args.video))
    try:
        if not capture.isOpened():
            raise ValueError("Could not open input")
        fps = capture.get(cv2.CAP_PROP_FPS)
        fps = fps if math.isfinite(fps) and fps > 0 else None
        detector = None
        if args.yunet_model is not None:
            detector = cv2.FaceDetectorYN.create(
                str(args.yunet_model), "", (320, 320), 0.85, 0.3, 5000
            )
        phone_detector = PhoneDetector(args.object_model) if args.object_model is not None else None
        if args.output is not None:
            args.output.mkdir(parents=True, exist_ok=False)
        with ExitStack() as stack:
            landmarker = stack.enter_context(mp.tasks.vision.FaceLandmarker.create_from_options(options))
            output = None
            if args.output is not None:
                output = stack.enter_context((args.output / "raw-signals.jsonl").open("x", encoding="utf-8"))
            recovery = None
            if args.recover_low_light:
                options.running_mode = mp.tasks.vision.RunningMode.IMAGE
                recovery = stack.enter_context(mp.tasks.vision.FaceLandmarker.create_from_options(options))
            return extract(
                args,
                capture,
                landmarker,
                output,
                fps,
                is_camera,
                detector,
                stop,
                recovery,
                on_record,
                phone_detector,
            )
    finally:
        capture.release()


def extract(
    args,
    capture,
    landmarker,
    output,
    fps,
    is_camera,
    detector,
    stop,
    recovery=None,
    on_record=None,
    phone_detector=None,
):
    source = "webcam" if is_camera else "video"
    session_id = getattr(args, "session_id", None) or uuid4().hex
    source_id = getattr(args, "source_id", None) or source
    stream_stdout = bool(getattr(args, "stdout", False))
    origin = perf_counter()
    start_utc = args.video_start_utc or datetime.now(timezone.utc)
    last_ms = -1
    sequence = 0
    failures = 0
    expected_frames = capture.get(cv2.CAP_PROP_FRAME_COUNT) if not is_camera else None
    with ExitStack() as stack:
        failure_log = None
        if args.output is not None:
            failure_log = stack.enter_context((args.output / "failure-cases.jsonl").open("x", encoding="utf-8"))
        diagnostic = None
        if args.blendshapes and args.output is not None:
            file = stack.enter_context((args.output / "blendshapes.csv").open(
                "x", newline="", encoding="utf-8"
            ))
            diagnostic = csv.writer(file)
            diagnostic.writerow(("sequence", "offset_ms", *BLENDSHAPES))
        while not stop.is_set() and (args.max_frames is None or sequence < args.max_frames):
            ok, frame = capture.read()
            if stop.is_set():
                break
            if not ok and not is_camera:
                if expected_frames and sequence < expected_frames:
                    raise ValueError(f"Video read ended at frame {sequence}; container reports {expected_frames:g}")
                break
            previous_ms = last_ms
            last_ms, clock = frame_offset_ms(capture, is_camera, fps, origin, sequence, last_ms)
            gap = last_ms - previous_ms if previous_ms >= 0 else None
            scores = {}
            retry = None
            if ok:
                failures = 0
                measurements, quality, scores, retry = analyze_frame(
                    frame, last_ms, landmarker, detector, recovery, phone_detector
                )
            else:
                failures += 1
                measurements, quality = EMPTY_MEASUREMENTS, "unavailable"
            timestamp = start_utc + timedelta(milliseconds=last_ms)
            record = {
                "schema_version": "0.1.0-draft",
                "schema_status": "DRAFT",
                "is_synthetic": bool(getattr(args, "synthetic", False)),
                "session_id": session_id,
                "source_id": source_id,
                "source": source,
                "sequence": sequence,
                "offset_ms": last_ms,
                "timestamp": timestamp.isoformat(timespec="milliseconds").replace("+00:00", "Z"),
                "quality": quality,
                "measurements": measurements,
            }
            serialized = json.dumps(record, allow_nan=False)
            if output is not None:
                output.write(serialized + "\n")
                if is_camera:
                    output.flush()
            if stream_stdout:
                sys.stdout.write(serialized + "\n")
                sys.stdout.flush()
            if on_record is not None:
                on_record(record)
            if failure_log is not None and (
                quality != "ok" or retry or (fps and gap is not None and gap > 2000 / fps)
            ):
                failure_log.write(json.dumps({
                    "sequence": sequence, "offset_ms": last_ms, "clock": clock,
                    "gap_ms": gap, "quality": quality, "face_count": measurements["face_count"],
                    "low_light_retry": retry,
                    "missing_measurements": [key for key, value in measurements.items() if value is None],
                }, allow_nan=False) + "\n")
                if is_camera:
                    failure_log.flush()
            if diagnostic is not None:
                diagnostic.writerow((sequence, last_ms, *(scores.get(name) for name in BLENDSHAPES)))
            sequence += 1
            if failures >= MAX_CONSECUTIVE_READ_FAILURES:
                raise ValueError(f"Webcam failed {failures} consecutive reads")
            if failures:
                stop.wait(0.05)
    if not sequence and not stop.is_set():
        raise ValueError("No decodable frames in the input")
    if args.output is not None:
        log_stream = sys.stderr if stream_stdout else sys.stdout
        print(f"Wrote {sequence} raw signal records to {args.output}", file=log_stream)
    return sequence


def analyze_frame(frame, offset_ms, landmarker, detector, recovery=None, phone_detector=None):
    rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
    image = mp.Image(image_format=mp.ImageFormat.SRGB, data=rgb)
    result = landmarker.detect_for_video(image, offset_ms)
    retry = None
    if recovery is not None and not result.face_landmarks:
        luminance = cv2.cvtColor(frame[::8, ::8], cv2.COLOR_BGR2GRAY)
        if luminance.mean() < 48 and luminance.std() >= 1.5:
            brighter = cv2.LUT(rgb, LOW_LIGHT_LUT)
            candidate = recovery.detect(mp.Image(image_format=mp.ImageFormat.SRGB, data=brighter))
            retry = "no_landmarks"
            if candidate.face_landmarks:
                result = candidate
                frame = cv2.cvtColor(brighter, cv2.COLOR_RGB2BGR)
                retry = "recovered"
    height, width = frame.shape[:2]
    detections = None
    if detector is not None:
        if tuple(detector.getInputSize()) != (width, height):
            detector.setInputSize((width, height))
        _, faces = detector.detect(frame)
        detections = faces if faces is not None else ()
    measurements, quality, matched = measure(result, width, height, detections)
    if phone_detector is not None:
        phone_detected, phone_confidence = phone_detector.detect(frame)
        measurements["phone_detected"] = phone_detected
        measurements["phone_confidence"] = phone_confidence
    scores = {item.category_name: item.score for item in result.face_blendshapes[0]} \
        if matched and result.face_blendshapes else {}
    return measurements, quality, scores, retry


if __name__ == "__main__":
    args = parse_args()
    stop = Event()
    signal.signal(signal.SIGINT, lambda *_: stop.set())
    try:
        run(args, stop)
    except (OSError, ValueError, RuntimeError) as exc:
        raise SystemExit(str(exc)) from exc
