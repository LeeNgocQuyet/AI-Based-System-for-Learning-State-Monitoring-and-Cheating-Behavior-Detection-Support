"""Unit and integration tests for AI Core 2.0.0, T19 live bridge, and T22 signal extraction."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from http.server import BaseHTTPRequestHandler, HTTPServer
import json
import numpy as np
from pathlib import Path
import site
import subprocess
import sys
import tempfile
from threading import Event, Thread
from typing import Any
import unittest
from uuid import UUID

AI_CORE_DIR = Path(__file__).resolve().parent
REPO_ROOT = AI_CORE_DIR.parent
EVENT_ENGINE_DIR = REPO_ROOT / "event-engine"

for candidate_dir in (str(AI_CORE_DIR), str(EVENT_ENGINE_DIR)):
    if candidate_dir not in sys.path:
        sys.path.insert(0, candidate_dir)

import extract_t22_signals  # noqa: E402
import live_bridge  # noqa: E402
from package_demo import write_blank_clip  # noqa: E402
import raw_signals  # noqa: E402
from rules_config import EngineConfig  # noqa: E402
from state_machine import RulesEngineV1  # noqa: E402

try:
    from jsonschema import Draft202012Validator, FormatChecker
except ImportError:
    user_site = site.getusersitepackages()
    if user_site and user_site not in sys.path:
        sys.path.append(user_site)
    from jsonschema import Draft202012Validator, FormatChecker

from evaluate_t22_report import run_evaluation_from_files  # noqa: E402

DEFAULT_MODEL = REPO_ROOT / "ai-core" / "results" / "t03" / "face_landmarker.task"
BACKEND_ALLOWED_KEYS = {
    "event_id",
    "schema_version",
    "session_id",
    "event_type",
    "occurred_at",
    "source",
    "duration_ms",
    "confidence",
    "metadata",
}
BACKEND_EXPECTED_SOURCES = {
    "EYES_CLOSED_LONG": {"AI_LEARNING"},
    "YAWN_DETECTED": {"AI_LEARNING"},
    "HEAD_NOD_DETECTED": {"AI_LEARNING"},
    "LOOK_AWAY_DETECTED": {"AI_LEARNING", "AI_EXAM"},
    "FACE_NOT_DETECTED": {"AI_LEARNING", "AI_EXAM"},
    "MULTIPLE_FACES_DETECTED": {"AI_EXAM"},
    "PHONE_DETECTED": {"AI_EXAM"},
}


def make_synthetic_stream(session_id: str = "550e8400-e29b-41d4-a716-446655440000") -> list[dict[str, Any]]:
    """Build a schema-valid raw-signal timeline triggering all 5 camera rules cleanly."""
    base_time = datetime(2026, 1, 1, 0, 0, 0, tzinfo=timezone.utc)
    step_ms = 250
    records: list[dict[str, Any]] = []

    def push_segment(
        duration_sec: float,
        face_count: int,
        ear: float | None = 0.30,
        mar: float | None = 0.03,
        yaw: float = 0.0,
        pitch: float = 0.0,
    ) -> None:
        steps = int(round((duration_sec * 1000) / step_ms))
        for _ in range(steps):
            seq = len(records)
            offset_ms = seq * step_ms
            ts = (base_time + timedelta(milliseconds=offset_ms)).isoformat(timespec="milliseconds").replace("+00:00", "Z")
            if face_count == 1:
                measurements = {
                    "face_count": 1,
                    "eye_aspect_ratio_left": ear,
                    "eye_aspect_ratio_right": ear,
                    "mouth_aspect_ratio": mar,
                    "head_pose_deg": {"yaw": yaw, "pitch": pitch, "roll": 0.0},
                }
                quality = "ok"
            else:
                measurements = {
                    "face_count": face_count,
                    "eye_aspect_ratio_left": None,
                    "eye_aspect_ratio_right": None,
                    "mouth_aspect_ratio": None,
                    "head_pose_deg": None,
                }
                quality = "degraded"
            records.append(
                {
                    "schema_version": "0.1.0-draft",
                    "schema_status": "DRAFT",
                    "is_synthetic": True,
                    "session_id": session_id,
                    "source_id": "synthetic-cam",
                    "timestamp": ts,
                    "source": "video",
                    "sequence": seq,
                    "offset_ms": offset_ms,
                    "quality": quality,
                    "measurements": measurements,
                }
            )

    push_segment(1.0, face_count=1)
    push_segment(4.0, face_count=1, ear=0.10)        # EYES_CLOSED (>= 3.0s)
    push_segment(3.0, face_count=1)                  # recover (>= 2.0s)
    push_segment(3.0, face_count=1, mar=0.22)        # MOUTH_OPEN on inner-lip scale (>= 2.0s)
    push_segment(2.5, face_count=1)                  # recover (>= 1.5s)
    push_segment(6.0, face_count=1, yaw=40.0)        # HEAD_TURNED (>= 5.0s)
    push_segment(3.0, face_count=1)                  # recover (>= 2.0s)
    push_segment(3.5, face_count=0)                  # FACE_NOT_DETECTED (>= 2.5s)
    push_segment(3.0, face_count=1)                  # recover (>= 2.0s)
    push_segment(3.5, face_count=2)                  # MULTIPLE_FACES (>= 2.5s)
    push_segment(3.0, face_count=1)                  # recover (>= 2.0s)
    return records


class TestAICoreAndIntegrations(unittest.TestCase):
    def test_phone_detector_decodes_coco_phone_class(self) -> None:
        class FakeNet:
            def setInput(self, blob: Any) -> None:
                self.blob = blob

            def forward(self) -> Any:
                output = np.zeros((1, 8400, 85), dtype=np.float32)
                output[0, 0, :5] = (320, 320, 80, 120, 1.0)
                output[0, 0, 5 + raw_signals.PHONE_CLASS_ID] = 2.4
                return output

        detector = raw_signals.PhoneDetector.__new__(raw_signals.PhoneDetector)
        detector.net = FakeNet()
        detector.confidence_threshold = 0.25
        detector.input_size = (640, 640)
        detected, confidence = detector.detect(np.zeros((480, 640, 3), dtype=np.uint8))

        self.assertTrue(detected)
        self.assertAlmostEqual(confidence, 0.6703, places=4)

    def test_phone_detector_decodes_yolo11_output_layout(self) -> None:
        class FakeNet:
            def setInput(self, blob: Any) -> None:
                self.blob = blob

            def forward(self) -> Any:
                output = np.zeros((1, 84, 8400), dtype=np.float32)
                output[0, :4, 0] = (320, 320, 80, 120)
                output[0, 4 + raw_signals.PHONE_CLASS_ID, 0] = 2.4
                return output

        detector = raw_signals.PhoneDetector.__new__(raw_signals.PhoneDetector)
        detector.net = FakeNet()
        detector.confidence_threshold = 0.25
        detector.input_size = (640, 640)
        detected, confidence = detector.detect(np.zeros((480, 640, 3), dtype=np.uint8))

        self.assertTrue(detected)
        self.assertAlmostEqual(confidence, 0.9168, places=4)

    def test_phone_detector_preserves_yolo11_probabilities_without_double_sigmoid(self) -> None:
        class FakeProbNet:
            def setInput(self, blob: Any) -> None:
                self.blob = blob

            def forward(self) -> Any:
                output = np.full((1, 84, 8400), 1e-6, dtype=np.float32)
                output[0, :4, 0] = (320, 320, 80, 120)
                output[0, 4 + raw_signals.PHONE_CLASS_ID, 0] = 0.82
                # Background anchor with tiny score where cell phone is slightly higher than others
                output[0, :4, 1] = (100, 100, 40, 40)
                output[0, 4 + raw_signals.PHONE_CLASS_ID, 1] = 2e-5
                return output

        detector = raw_signals.PhoneDetector.__new__(raw_signals.PhoneDetector)
        detector.net = FakeProbNet()
        detector.confidence_threshold = 0.28
        detector.input_size = (640, 640)
        detected, confidence = detector.detect(np.zeros((480, 640, 3), dtype=np.uint8))

        self.assertTrue(detected)
        self.assertAlmostEqual(confidence, 0.82, places=4)

        class FakeEmptyProbNet:
            def setInput(self, blob: Any) -> None:
                self.blob = blob

            def forward(self) -> Any:
                output = np.full((1, 84, 8400), 1e-6, dtype=np.float32)
                output[0, :4, 0] = (100, 100, 40, 40)
                output[0, 4 + raw_signals.PHONE_CLASS_ID, 0] = 5e-5
                return output

        detector.net = FakeEmptyProbNet()
        detected_empty, conf_empty = detector.detect(np.zeros((480, 640, 3), dtype=np.uint8))
        self.assertFalse(detected_empty)
        self.assertIsNone(conf_empty)

    def test_ai_server_cors_and_sequential_sessions(self) -> None:
        face_model = REPO_ROOT / "ai-core" / "models" / "face_landmarker.task"
        object_model = REPO_ROOT / "ai-core" / "models" / "yolo11n.onnx"
        if not face_model.is_file() or not object_model.is_file():
            self.skipTest("Local AI models not present")

        import ai_server
        import cv2
        from urllib import request as urllib_request

        class MockBackendHandler(BaseHTTPRequestHandler):
            def do_GET(self) -> None:  # noqa: N802
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.end_headers()
                self.wfile.write(json.dumps({
                    "data": {
                        "session_id": "550e8400-e29b-41d4-a716-446655440000",
                        "session_type": "EXAM",
                        "status": "ACTIVE",
                    }
                }).encode("utf-8"))

            def log_message(self, fmt: str, *args: Any) -> None:
                return

        backend_server = HTTPServer(("127.0.0.1", 0), MockBackendHandler)
        backend_thread = Thread(target=backend_server.serve_forever, daemon=True)
        backend_thread.start()

        args = ai_server.parse_args([
            "--host", "127.0.0.1",
            "--port", "0",
            "--face-model", str(face_model),
            "--object-model", str(object_model),
            "--backend-url", f"http://127.0.0.1:{backend_server.server_port}",
            "--learning-token", "learn-tok",
            "--exam-token", "exam-tok",
        ])
        ai_httpd = ai_server.create_server(args)
        ai_thread = Thread(target=ai_httpd.serve_forever, daemon=True)
        ai_thread.start()

        ok, buf = cv2.imencode(".jpg", np.zeros((120, 160, 3), dtype=np.uint8))
        self.assertTrue(ok)
        jpeg_bytes = buf.tobytes()

        try:
            base = f"http://127.0.0.1:{ai_httpd.server_port}"
            for origin in ("http://127.0.0.1:8080", "http://localhost:3000"):
                req = urllib_request.Request(
                    f"{base}/sessions",
                    data=json.dumps({
                        "session_id": "550e8400-e29b-41d4-a716-446655440000",
                        "access_token": "user-tok",
                    }).encode("utf-8"),
                    headers={"Content-Type": "application/json", "Origin": origin},
                    method="POST",
                )
                with urllib_request.urlopen(req, timeout=5) as resp:
                    self.assertEqual(resp.status, 201)
                    self.assertEqual(resp.headers.get("Access-Control-Allow-Origin"), origin)
                    ai_session_id = json.loads(resp.read().decode("utf-8"))["ai_session_id"]

                for _ in range(2):
                    frame_req = urllib_request.Request(
                        f"{base}/frames/{ai_session_id}",
                        data=jpeg_bytes,
                        headers={"Content-Type": "image/jpeg", "Origin": origin},
                        method="POST",
                    )
                    with urllib_request.urlopen(frame_req, timeout=10) as fresp:
                        self.assertEqual(fresp.status, 200)
                        payload = json.loads(fresp.read().decode("utf-8"))
                        self.assertEqual(payload["face_count"], 0)
                        self.assertFalse(payload["phone_detected"])

                del_req = urllib_request.Request(f"{base}/sessions/{ai_session_id}", method="DELETE")
                with urllib_request.urlopen(del_req, timeout=5) as dresp:
                    self.assertEqual(dresp.status, 200)
        finally:
            ai_httpd.shutdown()
            ai_httpd.server_close()
            backend_server.shutdown()
            backend_server.server_close()

    def test_phone_rule_emits_exam_event_with_backend_mapping(self) -> None:
        base_time = datetime(2026, 1, 1, tzinfo=timezone.utc)
        records = []
        for sequence in range(16):
            detected = sequence < 10
            records.append({
                "schema_version": "0.1.0-draft",
                "schema_status": "DRAFT",
                "is_synthetic": True,
                "session_id": "550e8400-e29b-41d4-a716-446655440000",
                "source_id": "synthetic-cam",
                "timestamp": (
                    base_time + timedelta(milliseconds=sequence * 250)
                ).isoformat(timespec="milliseconds").replace("+00:00", "Z"),
                "source": "video",
                "sequence": sequence,
                "offset_ms": sequence * 250,
                "quality": "ok",
                "measurements": {
                    "face_count": 1,
                    "eye_aspect_ratio_left": 0.30,
                    "eye_aspect_ratio_right": 0.30,
                    "mouth_aspect_ratio": 0.03,
                    "head_pose_deg": {"yaw": 0.0, "pitch": 0.0, "roll": 0.0},
                    "phone_detected": detected,
                    "phone_confidence": 0.91 if detected else None,
                },
            })

        engine = RulesEngineV1(config=EngineConfig(), validate_schemas=True)
        events = engine.process_stream(records)
        phone_events = [event for event in events if event["event_type"] == "PHONE_DETECTED"]
        self.assertEqual(len(phone_events), 1)
        self.assertEqual(phone_events[0]["duration_ms"], 2250)

        payload = live_bridge.adapt_event_for_backend(
            phone_events[0],
            "550e8400-e29b-41d4-a716-446655440000",
            "EXAM",
        )
        self.assertIsNotNone(payload)
        self.assertEqual(payload["event_type"], "PHONE_DETECTED")
        self.assertEqual(payload["source"], "AI_EXAM")
        self.assertEqual(payload["confidence"], None)
        self.assertEqual(payload["metadata"]["evidence"]["phone_confidence"], 0.91)

    def test_head_nod_rule_emits_learning_event(self) -> None:
        base_time = datetime(2026, 1, 1, tzinfo=timezone.utc)
        records = []
        for sequence in range(18):
            pitch = 24.0 if sequence in {2, 4, 6, 8, 10, 12} else 0.0
            records.append({
                "schema_version": "0.1.0-draft",
                "schema_status": "DRAFT",
                "is_synthetic": True,
                "session_id": "550e8400-e29b-41d4-a716-446655440000",
                "source_id": "synthetic-cam",
                "timestamp": (
                    base_time + timedelta(milliseconds=sequence * 250)
                ).isoformat(timespec="milliseconds").replace("+00:00", "Z"),
                "source": "video",
                "sequence": sequence,
                "offset_ms": sequence * 250,
                "quality": "ok",
                "measurements": {
                    "face_count": 1,
                    "eye_aspect_ratio_left": 0.30,
                    "eye_aspect_ratio_right": 0.30,
                    "mouth_aspect_ratio": 0.03,
                    "head_pose_deg": {"yaw": 0.0, "pitch": pitch, "roll": 0.0},
                },
            })

        engine = RulesEngineV1(config=EngineConfig(), validate_schemas=True)
        events = engine.process_stream(records)
        nod_events = [event for event in events if event["event_type"] == "HEAD_NOD"]
        self.assertEqual(len(nod_events), 1)
        payload = live_bridge.adapt_event_for_backend(
            nod_events[0],
            "550e8400-e29b-41d4-a716-446655440000",
            "LEARNING",
        )
        self.assertIsNotNone(payload)
        self.assertEqual(payload["event_type"], "HEAD_NOD_DETECTED")
        self.assertEqual(payload["source"], "AI_LEARNING")

    def test_raw_signals_cli_argument_validation(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            fake_model = tmp_path / "model.task"
            fake_video = tmp_path / "clip.avi"
            fake_model.write_bytes(b"stub")
            fake_video.write_bytes(b"stub")

            args = raw_signals.parse_args([
                "--video", str(fake_video),
                "--model", str(fake_model),
                "--stdout",
                "--session-id", "  session-abc  ",
                "--source-id", "  cam-01  ",
            ])
            self.assertIsNone(args.output)
            self.assertTrue(args.stdout)
            self.assertEqual(args.session_id, "session-abc")
            self.assertEqual(args.source_id, "cam-01")

            with self.assertRaises(SystemExit):
                raw_signals.parse_args([
                    "--video", str(fake_video),
                    "--model", str(fake_model),
                ])

            with self.assertRaises(SystemExit):
                raw_signals.parse_args([
                    "--video", str(fake_video),
                    "--model", str(fake_model),
                    "--stdout",
                    "--blendshapes",
                ])

    def test_live_bridge_learning_and_exam_backend_contracts(self) -> None:
        received_requests: list[tuple[str, str | None, dict[str, Any]]] = []

        class MockBackendHandler(BaseHTTPRequestHandler):
            def do_POST(self) -> None:  # noqa: N802
                length = int(self.headers.get("Content-Length", "0"))
                payload = json.loads(self.rfile.read(length).decode("utf-8"))
                received_requests.append((self.path, self.headers.get("Authorization"), payload))
                self.send_response(201)
                self.send_header("Content-Type", "application/json")
                self.end_headers()
                self.wfile.write(b'{"data": {}}')

            def log_message(self, fmt: str, *args: Any) -> None:
                return

        session_uuid = "550e8400-e29b-41d4-a716-446655440000"
        stream = make_synthetic_stream(session_uuid)

        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            signals_path = tmp_path / "signals.jsonl"
            with signals_path.open("w", encoding="utf-8", newline="\n") as f:
                for row in stream:
                    f.write(json.dumps(row) + "\n")

            server = HTTPServer(("127.0.0.1", 0), MockBackendHandler)
            port = server.server_port
            server_thread = Thread(target=server.serve_forever, daemon=True)
            server_thread.start()
            try:
                # 1. LEARNING session with inner-lip MAR calibration
                learning_args = live_bridge.parse_args([
                    "--signals-in", str(signals_path),
                    "--session-id", session_uuid,
                    "--session-type", "LEARNING",
                    "--inner-lip-mar-preset",
                    "--api-base-url", f"http://127.0.0.1:{port}",
                    "--service-token", "svc-token-123",
                ])
                learning_stats = live_bridge.run_bridge(learning_args, Event())
                self.assertEqual(learning_stats["draft_events_emitted"], 5)
                self.assertEqual(learning_stats["backend_events_adapted"], 4)
                self.assertEqual(learning_stats["backend_events_delivered"], 4)

                learning_types = [req[2]["event_type"] for req in received_requests]
                self.assertEqual(
                    set(learning_types),
                    {"EYES_CLOSED_LONG", "YAWN_DETECTED", "LOOK_AWAY_DETECTED", "FACE_NOT_DETECTED"},
                )
                for path, auth_hdr, payload in received_requests:
                    self.assertEqual(path, f"/api/v1/sessions/{session_uuid}/events")
                    self.assertEqual(auth_hdr, "Bearer svc-token-123")
                    self.assertEqual(set(payload.keys()), BACKEND_ALLOWED_KEYS)
                    self.assertEqual(payload["schema_version"], "1.0.0")
                    self.assertEqual(str(UUID(payload["session_id"])), session_uuid)
                    UUID(payload["event_id"])
                    self.assertTrue(payload["occurred_at"].endswith("Z"))
                    self.assertIn(payload["source"], BACKEND_EXPECTED_SOURCES[payload["event_type"]])

                # 2. EXAM session
                received_requests.clear()
                exam_args = live_bridge.parse_args([
                    "--signals-in", str(signals_path),
                    "--session-id", session_uuid,
                    "--session-type", "EXAM",
                    "--inner-lip-mar-preset",
                    "--api-base-url", f"http://127.0.0.1:{port}",
                    "--service-token", "svc-exam-456",
                ])
                exam_stats = live_bridge.run_bridge(exam_args, Event())
                self.assertEqual(exam_stats["draft_events_emitted"], 5)
                self.assertEqual(exam_stats["backend_events_adapted"], 3)
                self.assertEqual(exam_stats["backend_events_delivered"], 3)

                exam_types = {req[2]["event_type"] for req in received_requests}
                self.assertEqual(
                    exam_types,
                    {"LOOK_AWAY_DETECTED", "FACE_NOT_DETECTED", "MULTIPLE_FACES_DETECTED"},
                )
            finally:
                server.shutdown()
                server.server_close()

    def test_live_bridge_offline_dead_letter_fallback(self) -> None:
        session_uuid = "550e8400-e29b-41d4-a716-446655440000"
        stream = make_synthetic_stream(session_uuid)
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            signals_path = tmp_path / "signals.jsonl"
            dead_letter = tmp_path / "failed.jsonl"
            with signals_path.open("w", encoding="utf-8", newline="\n") as f:
                for row in stream:
                    f.write(json.dumps(row) + "\n")

            args = live_bridge.parse_args([
                "--signals-in", str(signals_path),
                "--session-id", session_uuid,
                "--session-type", "EXAM",
                "--api-base-url", "http://127.0.0.1:1",
                "--failed-events-out", str(dead_letter),
            ])
            poster = live_bridge.BackendEventPoster("http://127.0.0.1:1", timeout_sec=0.2, max_retries=0)
            ok, _, err = poster.post_event(session_uuid, {"test": True})
            self.assertFalse(ok)
            self.assertTrue(bool(err))

            stats = live_bridge.run_bridge(args, Event())
            self.assertEqual(stats["backend_events_failed"], 3)
            self.assertTrue(dead_letter.is_file())
            queued = [json.loads(line) for line in dead_letter.read_text(encoding="utf-8").splitlines() if line]
            self.assertEqual(len(queued), 3)

    @unittest.skipUnless(DEFAULT_MODEL.is_file(), "Local MediaPipe face_landmarker.task not present")
    def test_end_to_end_extraction_stdout_and_t22_compatibility(self) -> None:
        schema = json.loads((REPO_ROOT / "shared/schemas/raw-signals.schema.json").read_text(encoding="utf-8"))
        validator = Draft202012Validator(schema, format_checker=FormatChecker())

        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            blank_video = tmp_path / "blank.avi"
            write_blank_clip(blank_video, frames=15)

            # 1. Test --stdout pure JSONL streaming without --output directory
            proc = subprocess.run(
                [
                    sys.executable,
                    str(AI_CORE_DIR / "raw_signals.py"),
                    "--video", str(blank_video),
                    "--model", str(DEFAULT_MODEL),
                    "--stdout",
                    "--synthetic",
                    "--session-id", "stream-session-01",
                    "--source-id", "cam-test",
                ],
                capture_output=True,
                text=True,
                check=True,
            )
            lines = [json.loads(line) for line in proc.stdout.splitlines() if line.strip()]
            self.assertEqual(len(lines), 15)
            for idx, record in enumerate(lines):
                validator.validate(record)
                self.assertEqual(record["session_id"], "stream-session-01")
                self.assertEqual(record["source_id"], "cam-test")
                self.assertEqual(record["sequence"], idx)

            # 2. Test extract_t22_signals.py -> evaluate_t22_report.py handoff
            signals_dir = tmp_path / "ai-signals"
            t22_args = extract_t22_signals.parse_args([
                "--clip", f"pilot_p01_one_take={blank_video}",
                "--model", str(DEFAULT_MODEL),
                "--signals-dir", str(signals_dir),
                "--synthetic",
                "--recover-low-light",
            ])
            manifest = extract_t22_signals.extract_all(t22_args)
            self.assertIn("pilot_p01_one_take", manifest["clips"])
            self.assertTrue((signals_dir / "pilot_p01_one_take.jsonl").is_file())
            self.assertTrue((signals_dir / "extraction-manifest.json").is_file())

            report = run_evaluation_from_files(
                labels_path=REPO_ROOT / "docs/evaluation/pilot-labels.v1.json",
                signals_dir=signals_dir,
                split_config_path=REPO_ROOT / "docs/evaluation/evaluation-split.json",
                split_name="tune_dev",
                mode="tune",
            )
            self.assertTrue(report.has_labeled_evaluation)
            self.assertIn("pilot_p01_one_take", report.evaluated_clip_ids)


if __name__ == "__main__":
    unittest.main()
