"""Local browser-to-AI bridge for EduFocus webcam monitoring."""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
import json
import logging
import os
from pathlib import Path
import re
import signal
from threading import Event, Lock
from time import perf_counter
from typing import Any
from urllib import error as urllib_error
from urllib import request as urllib_request
from uuid import uuid4

import cv2
import mediapipe as mp
import numpy as np

from live_bridge import BackendEventPoster, adapt_event_for_backend
from raw_signals import PhoneDetector, analyze_frame
from rules_config import EngineConfig
from state_machine import RulesEngineV1

logger = logging.getLogger("ai_core.ai_server")

LOCAL_ORIGIN_RE = re.compile(r"^https?://(localhost|127\.0\.0\.1)(:\d+)?$", re.IGNORECASE)


def _create_face_landmarker(face_model: Path):
    options = mp.tasks.vision.FaceLandmarkerOptions(
        base_options=mp.tasks.BaseOptions(model_asset_path=str(face_model)),
        running_mode=mp.tasks.vision.RunningMode.VIDEO,
        num_faces=2,
        output_face_blendshapes=False,
        output_facial_transformation_matrixes=True,
    )
    return mp.tasks.vision.FaceLandmarker.create_from_options(options)


class AISession:
    def __init__(
        self,
        session_id: str,
        session_type: str,
        source_id: str,
        face_model: Path,
        phone_detector: PhoneDetector | None,
        engine: RulesEngineV1,
        poster: BackendEventPoster,
    ) -> None:
        self.session_id = session_id
        self.session_type = session_type
        self.source_id = source_id
        self.engine = engine
        self.poster = poster
        self.landmarker = _create_face_landmarker(face_model)
        self.detector = None
        self.recovery = None
        self.phone_detector = phone_detector
        self.sequence = 0
        self.started = perf_counter()
        self.last_seen = self.started
        self._last_offset_ms = -1
        self.lock = Lock()
        self._closed = False

    def close(self) -> None:
        with self.lock:
            if self._closed:
                return
            self._closed = True
            landmarker = getattr(self, "landmarker", None)
            self.landmarker = None
            if landmarker is not None:
                try:
                    landmarker.close()
                except Exception:
                    pass

    def process_frame(self, jpeg: bytes) -> dict[str, Any]:
        frame = cv2.imdecode(np.frombuffer(jpeg, dtype=np.uint8), cv2.IMREAD_COLOR)
        if frame is None:
            raise ValueError("Invalid JPEG frame")

        with self.lock:
            if self._closed or self.landmarker is None:
                raise ValueError("AI session is closed")
            now = perf_counter()
            self.last_seen = now
            raw_offset_ms = max(0, round((now - self.started) * 1000))
            offset_ms = max(self._last_offset_ms + 1, raw_offset_ms)
            self._last_offset_ms = offset_ms
            timestamp = datetime.now(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")
            measurements, quality, _, retry = analyze_frame(
                frame,
                offset_ms,
                self.landmarker,
                self.detector,
                self.recovery,
                self.phone_detector,
            )
            record = {
                "schema_version": "0.1.0-draft",
                "schema_status": "DRAFT",
                "is_synthetic": False,
                "session_id": self.session_id,
                "source_id": self.source_id,
                "timestamp": timestamp,
                "source": "webcam",
                "sequence": self.sequence,
                "offset_ms": offset_ms,
                "quality": quality,
                "measurements": measurements,
            }
            self.sequence += 1
            events = self.engine.process_raw_signal(record)
            delivered = []
            delivery_errors = []
            session_ended = False
            for draft_event in events:
                payload = adapt_event_for_backend(draft_event, self.session_id, self.session_type)
                if payload is None:
                    continue
                ok, status_code, error = self.poster.post_event(self.session_id, payload)
                if not ok:
                    logger.warning("Failed to deliver %s: %s", payload["event_type"], error)
                    delivery_errors.append({
                        "event_type": payload["event_type"],
                        "status_code": status_code,
                        "error": error,
                    })
                    if status_code == 409 and "ACTIVE" in error:
                        session_ended = True
                    continue
                delivered.append(payload)
                logger.info("Delivered %s (HTTP %s)", payload["event_type"], status_code)
            return {
                "sequence": record["sequence"],
                "quality": quality,
                "face_count": measurements["face_count"],
                "phone_detected": measurements.get("phone_detected"),
                "phone_confidence": measurements.get("phone_confidence"),
                "events": delivered,
                "delivery_errors": delivery_errors,
                "session_ended": session_ended,
                "low_light_retry": retry,
            }


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8010)
    parser.add_argument(
        "--face-model",
        type=Path,
        default=Path(__file__).resolve().parent / "models" / "face_landmarker.task",
    )
    parser.add_argument(
        "--object-model",
        type=Path,
        default=Path(__file__).resolve().parent / "models" / "yolo11n.onnx",
    )
    parser.add_argument("--backend-url", default="http://127.0.0.1:8000")
    parser.add_argument("--learning-token", default=os.getenv("AI_LEARNING_TOKEN", ""))
    parser.add_argument("--exam-token", default=os.getenv("AI_EXAM_TOKEN", ""))
    args = parser.parse_args(argv)
    if not args.learning_token or not args.exam_token:
        parser.error("--learning-token and --exam-token are required (or set AI_LEARNING_TOKEN / AI_EXAM_TOKEN)")
    if not args.face_model.is_file():
        parser.error("--face-model must point to an existing MediaPipe .task file")
    if not args.object_model.is_file():
        parser.error("--object-model must point to an existing ONNX file")
    return args


def create_server(args: argparse.Namespace):
    from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
    from urllib.parse import urlparse

    phone_detector = PhoneDetector(args.object_model)
    sessions: dict[str, AISession] = {}
    sessions_lock = Lock()

    def _candidate_backend_urls() -> list[str]:
        base = args.backend_url.rstrip("/")
        candidates = [base]
        if "127.0.0.1" in base:
            candidates.append(base.replace("127.0.0.1", "localhost", 1))
        elif "localhost" in base:
            candidates.append(base.replace("localhost", "127.0.0.1", 1))
        return candidates

    def verify_session(session_id: str, access_token: str) -> tuple[dict[str, Any], str]:
        last_os_err: OSError | None = None
        for backend_base in _candidate_backend_urls():
            url = f"{backend_base}/api/v1/sessions/{session_id}"
            req = urllib_request.Request(url, headers={"Authorization": f"Bearer {access_token}"})
            try:
                with urllib_request.urlopen(req, timeout=5) as response:
                    return json.loads(response.read().decode("utf-8"))["data"], backend_base
            except urllib_error.HTTPError as exc:
                detail = exc.read().decode("utf-8", errors="replace")
                raise ValueError(f"Backend rejected session: HTTP {exc.code} {detail}") from exc
            except OSError as exc:
                last_os_err = exc
        raise ValueError(f"Cannot reach backend: {last_os_err}")

    def _prune_stale_sessions(max_idle_sec: float = 1800.0) -> None:
        now = perf_counter()
        stale: list[AISession] = []
        with sessions_lock:
            for key, sess in list(sessions.items()):
                if now - sess.last_seen > max_idle_sec:
                    stale.append(sessions.pop(key))
        for sess in stale:
            sess.close()

    class Handler(BaseHTTPRequestHandler):
        def _cors(self) -> None:
            origin = self.headers.get("Origin", "").strip()
            if origin and LOCAL_ORIGIN_RE.match(origin):
                self.send_header("Access-Control-Allow-Origin", origin)
            else:
                self.send_header("Access-Control-Allow-Origin", "http://localhost:8080")
            self.send_header("Vary", "Origin")
            self.send_header("Access-Control-Allow-Headers", "Content-Type, Authorization")
            self.send_header("Access-Control-Allow-Methods", "GET, POST, DELETE, OPTIONS")

        def _json(self, status: int, payload: dict[str, Any]) -> None:
            body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
            self.send_response(status)
            self._cors()
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def do_OPTIONS(self) -> None:
            self.send_response(204)
            self._cors()
            self.end_headers()

        def do_GET(self) -> None:
            if urlparse(self.path).path == "/health":
                self._json(200, {"status": "ok", "service": "ai-core-browser-bridge"})
                return
            self._json(404, {"detail": "Not found"})

        def do_POST(self) -> None:
            parsed = urlparse(self.path)
            if parsed.path == "/sessions":
                _prune_stale_sessions()
                length = int(self.headers.get("Content-Length", "0"))
                try:
                    payload = json.loads(self.rfile.read(length).decode("utf-8"))
                    session_id = str(payload["session_id"])
                    access_token = str(payload["access_token"])
                    backend_session, active_backend_url = verify_session(session_id, access_token)
                    session_type = str(backend_session["session_type"])
                    if backend_session["status"] != "ACTIVE":
                        raise ValueError("Session is not active")
                    ai_session_id = uuid4().hex
                    token = args.learning_token if session_type == "LEARNING" else args.exam_token
                    ai_session = AISession(
                        session_id=session_id,
                        session_type=session_type,
                        source_id=f"browser-{ai_session_id[:8]}",
                        face_model=args.face_model,
                        phone_detector=phone_detector,
                        engine=RulesEngineV1(config=EngineConfig.for_live_webcam(), validate_schemas=True),
                        poster=BackendEventPoster(active_backend_url, token),
                    )
                    with sessions_lock:
                        sessions[ai_session_id] = ai_session
                    self._json(201, {"ai_session_id": ai_session_id, "session_type": session_type})
                except (KeyError, ValueError, json.JSONDecodeError) as exc:
                    self._json(400, {"detail": str(exc)})
                except Exception as exc:
                    logger.exception("Unexpected error starting AI session")
                    self._json(500, {"detail": f"AI server error: {exc}"})
                return

            parts = parsed.path.strip("/").split("/")
            if len(parts) == 2 and parts[0] == "frames":
                ai_session_id = parts[1]
                with sessions_lock:
                    ai_session = sessions.get(ai_session_id)
                if ai_session is None:
                    self._json(404, {"detail": "AI session not found"})
                    return
                length = int(self.headers.get("Content-Length", "0"))
                if length <= 0 or length > 5_000_000:
                    self._json(413, {"detail": "Frame exceeds 5 MB"})
                    return
                try:
                    result = ai_session.process_frame(self.rfile.read(length))
                    self._json(200, result)
                except ValueError as exc:
                    self._json(400, {"detail": str(exc)})
                except Exception as exc:
                    logger.exception("Unexpected error processing AI frame")
                    self._json(500, {"detail": f"AI frame error: {exc}"})
                return

            self._json(404, {"detail": "Not found"})

        def do_DELETE(self) -> None:
            parts = urlparse(self.path).path.strip("/").split("/")
            if len(parts) == 2 and parts[0] == "sessions":
                with sessions_lock:
                    removed = sessions.pop(parts[1], None)
                if removed is not None:
                    removed.close()
                self._json(200, {"status": "closed"})
                return
            self._json(404, {"detail": "Not found"})

        def log_message(self, fmt: str, *args: Any) -> None:
            logger.info("%s - %s", self.address_string(), fmt % args)

    return ThreadingHTTPServer((args.host, args.port), Handler)


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s | %(message)s")
    args = parse_args()
    server = create_server(args)
    stop = Event()
    signal.signal(signal.SIGINT, lambda *_: stop.set())
    logger.info("AI Core browser bridge listening on http://%s:%s", args.host, args.port)
    try:
        server.serve_forever()
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
