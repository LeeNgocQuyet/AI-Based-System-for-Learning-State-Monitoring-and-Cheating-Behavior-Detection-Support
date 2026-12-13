"""Unit and integration tests for AI Core 2.0.0, T19 live bridge, and T22 signal extraction."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from http.server import BaseHTTPRequestHandler, HTTPServer
import json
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
    "LOOK_AWAY_DETECTED": {"AI_LEARNING", "AI_EXAM"},
    "FACE_NOT_DETECTED": {"AI_LEARNING", "AI_EXAM"},
    "MULTIPLE_FACES_DETECTED": {"AI_EXAM"},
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
