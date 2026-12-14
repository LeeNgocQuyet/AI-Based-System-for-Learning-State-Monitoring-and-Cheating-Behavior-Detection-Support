"""Realtime & replay bridge: AI Core -> Event Engine (RulesEngineV1) -> Backend Event API (T19)."""

from __future__ import annotations

import argparse
import json
import logging
from pathlib import Path
import signal
import sys
from threading import Event
import time
from typing import Any
from urllib import error as urllib_error
from urllib import request as urllib_request
from uuid import NAMESPACE_URL, UUID, uuid4, uuid5

AI_CORE_DIR = Path(__file__).resolve().parent
REPO_ROOT = AI_CORE_DIR.parent
EVENT_ENGINE_DIR = REPO_ROOT / "event-engine"

for candidate_dir in (str(AI_CORE_DIR), str(EVENT_ENGINE_DIR)):
    if candidate_dir not in sys.path:
        sys.path.insert(0, candidate_dir)

import raw_signals  # noqa: E402
from rules_config import EngineConfig  # noqa: E402
from run_engine import load_signal_stream  # noqa: E402
from state_machine import RulesEngineV1  # noqa: E402

logger = logging.getLogger("ai_core.live_bridge")

# Maps RulesEngineV1 (shared/schemas/event.schema.json 0.1.0-draft) event types
# to Backend EventIngest v1.0.0 taxonomy and allowed session types.
BACKEND_EVENT_MAP: dict[str, tuple[str, frozenset[str]]] = {
    "EYES_CLOSED": ("EYES_CLOSED_LONG", frozenset({"LEARNING"})),
    "MOUTH_OPEN": ("YAWN_DETECTED", frozenset({"LEARNING"})),
    "HEAD_TURNED": ("LOOK_AWAY_DETECTED", frozenset({"LEARNING", "EXAM"})),
    "FACE_NOT_DETECTED": ("FACE_NOT_DETECTED", frozenset({"LEARNING", "EXAM"})),
    "MULTIPLE_FACES": ("MULTIPLE_FACES_DETECTED", frozenset({"EXAM"})),
}

SESSION_TYPE_TO_SOURCE: dict[str, str] = {
    "LEARNING": "AI_LEARNING",
    "EXAM": "AI_EXAM",
}


def normalize_session_uuid(raw_session_id: str | None) -> str:
    """Return a canonical UUID string for Backend session endpoints."""
    if not raw_session_id:
        return str(uuid4())
    cleaned = raw_session_id.strip()
    try:
        return str(UUID(cleaned))
    except ValueError:
        return str(uuid5(NAMESPACE_URL, f"edufocus-session:{cleaned}"))


def adapt_event_for_backend(
    draft_event: dict[str, Any],
    session_uuid: str,
    session_type: str = "LEARNING",
) -> dict[str, Any] | None:
    """Convert a RulesEngineV1 0.1.0-draft event into a Backend EventIngest 1.0.0 payload.

    Returns None when the event type does not apply to the active session_type
    (for example MULTIPLE_FACES during a LEARNING session or EYES_CLOSED during an EXAM session).
    """
    normalized_type = session_type.upper()
    if normalized_type not in SESSION_TYPE_TO_SOURCE:
        raise ValueError(f"Unsupported session_type: {session_type}")

    draft_type = str(draft_event["event_type"])
    mapping = BACKEND_EVENT_MAP.get(draft_type)
    if mapping is None:
        return None
    backend_event_type, allowed_session_types = mapping
    if normalized_type not in allowed_session_types:
        return None

    canonical_session = str(UUID(session_uuid))
    raw_event_id = str(draft_event["event_id"])
    try:
        canonical_event_id = str(UUID(raw_event_id))
    except ValueError:
        seed = f"edufocus-event:{canonical_session}:{raw_event_id}:{draft_event['started_at']}"
        canonical_event_id = str(uuid5(NAMESPACE_URL, seed))

    return {
        "event_id": canonical_event_id,
        "schema_version": "1.0.0",
        "session_id": canonical_session,
        "event_type": backend_event_type,
        "occurred_at": draft_event["started_at"],
        "source": SESSION_TYPE_TO_SOURCE[normalized_type],
        "duration_ms": int(draft_event["duration_ms"]),
        "confidence": None,
        "metadata": {
            "draft_schema_version": draft_event.get("schema_version", "0.1.0-draft"),
            "draft_event_id": raw_event_id,
            "draft_event_type": draft_type,
            "draft_source": draft_event.get("source"),
            "source_id": draft_event.get("source_id"),
            "is_synthetic": bool(draft_event.get("is_synthetic", False)),
            "started_at": draft_event.get("started_at"),
            "ended_at": draft_event.get("ended_at"),
            "emitted_at": draft_event.get("timestamp"),
            "start_offset_ms": draft_event.get("start_offset_ms"),
            "end_offset_ms": draft_event.get("end_offset_ms"),
            "evidence": draft_event.get("evidence"),
        },
    }


class BackendEventPoster:
    """Minimal stdlib HTTP client with retry and offline fallback queue for EventIngest."""

    def __init__(
        self,
        api_base_url: str,
        service_token: str | None = None,
        timeout_sec: float = 5.0,
        max_retries: int = 2,
        backoff_sec: float = 0.25,
    ):
        self.api_base_url = api_base_url.rstrip("/")
        self.service_token = service_token
        self.timeout_sec = timeout_sec
        self.max_retries = max(0, max_retries)
        self.backoff_sec = max(0.0, backoff_sec)

    def post_event(self, session_uuid: str, payload: dict[str, Any]) -> tuple[bool, int | None, str]:
        url = f"{self.api_base_url}/api/v1/sessions/{session_uuid}/events"
        body = json.dumps(payload, allow_nan=False).encode("utf-8")
        headers = {"Content-Type": "application/json", "Accept": "application/json"}
        if self.service_token:
            headers["Authorization"] = f"Bearer {self.service_token}"

        last_status: int | None = None
        last_error = ""
        for attempt in range(self.max_retries + 1):
            req = urllib_request.Request(url, data=body, headers=headers, method="POST")
            try:
                with urllib_request.urlopen(req, timeout=self.timeout_sec) as resp:
                    status_code = resp.getcode()
                    if status_code in (200, 201):
                        return True, status_code, ""
                    last_status = status_code
                    last_error = f"Unexpected HTTP status {status_code}"
            except urllib_error.HTTPError as exc:
                last_status = exc.code
                detail = exc.read().decode("utf-8", errors="replace")[:300]
                last_error = f"HTTP {exc.code}: {detail}"
                if exc.code not in (429, 502, 503, 504):
                    break
            except OSError as exc:
                last_error = str(exc)

            if attempt < self.max_retries and self.backoff_sec > 0:
                time.sleep(self.backoff_sec * (2 ** attempt))

        return False, last_status, last_error


def build_engine_config(
    mar_onset: float | None = None,
    mar_offset: float | None = None,
    inner_lip_mar_preset: bool = False,
    live_mode: bool = False,
) -> EngineConfig:
    if live_mode:
        cfg = EngineConfig.for_live_webcam(inner_lip_mar=inner_lip_mar_preset, low_latency=True)
    else:
        cfg = EngineConfig()
        if inner_lip_mar_preset:
            cfg.mar_onset_threshold = 0.18
            cfg.mar_offset_threshold = 0.10
    if mar_onset is not None:
        cfg.mar_onset_threshold = mar_onset
    if mar_offset is not None:
        cfg.mar_offset_threshold = mar_offset
    if cfg.mar_offset_threshold >= cfg.mar_onset_threshold:
        raise ValueError("mar_offset_threshold must be strictly less than mar_onset_threshold")
    return cfg


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--video", type=Path, help="Input video file for AI Core extraction")
    source.add_argument("--camera", type=int, help="Webcam index for live AI Core extraction")
    source.add_argument("--signals-in", type=Path, help="Replay an existing raw-signals JSON/JSONL file")

    parser.add_argument("--model", type=Path, help="MediaPipe FaceLandmarker .task file (required for video/camera)")
    parser.add_argument("--yunet-model", type=Path, help="Optional YuNet ONNX model for multi-face detection")
    parser.add_argument("--raw-output", type=Path, help="Optional new directory to persist AI Core raw-signals logs")
    parser.add_argument("--max-frames", type=int)
    parser.add_argument("--max-faces", type=int, default=2)
    parser.add_argument("--blendshapes", action="store_true")
    parser.add_argument("--recover-low-light", action="store_true")
    parser.add_argument("--synthetic", action="store_true")
    parser.add_argument("--video-start-utc")

    parser.add_argument("--session-id", help="Backend session UUID (generated if omitted)")
    parser.add_argument("--source-id", help="Source identifier for raw signals")
    parser.add_argument("--session-type", choices=("LEARNING", "EXAM"), default="LEARNING")

    parser.add_argument("--inner-lip-mar-preset", action="store_true",
                        help="Calibrate MAR hysteresis (0.18 / 0.10) to AI Core inner-lip scale")
    parser.add_argument("--mar-onset", type=float, help="Custom MAR onset threshold override")
    parser.add_argument("--mar-offset", type=float, help="Custom MAR offset threshold override")
    parser.add_argument("--live-mode", action="store_true", default=None,
                        help="Enable low-latency emit_on_onset rules (default for --camera/--video)")
    parser.add_argument("--no-live-mode", dest="live_mode", action="store_false",
                        help="Disable low-latency emit_on_onset rules")

    parser.add_argument("--api-base-url", default="http://127.0.0.1:8000", help="Backend API base URL")
    parser.add_argument("--service-token", help="JWT service token for Backend /events ingestion")
    parser.add_argument("--dry-run", action="store_true", help="Do not send HTTP requests to Backend")
    parser.add_argument("--draft-events-out", type=Path, help="Write emitted 0.1.0-draft events JSON")
    parser.add_argument("--backend-events-out", type=Path, help="Write adapted Backend 1.0.0 payloads JSONL")
    parser.add_argument("--failed-events-out", type=Path, help="Dead-letter JSONL file for failed HTTP deliveries")
    parser.add_argument("--reason-logs-out", type=Path, help="Write Event Engine reason logs JSONL")

    args = parser.parse_args(argv)
    if args.signals_in is None:
        if args.model is None or not args.model.is_file():
            parser.error("--model must point to an existing .task file when using --video or --camera")
        if args.video is not None and not args.video.is_file():
            parser.error("--video must point to an existing video file")
    elif not args.signals_in.is_file():
        parser.error("--signals-in must point to an existing raw-signals file")
    return args


def run_bridge(args: argparse.Namespace, stop: Event) -> dict[str, int]:
    live_mode = args.live_mode if args.live_mode is not None else (args.signals_in is None)
    cfg = build_engine_config(
        mar_onset=args.mar_onset,
        mar_offset=args.mar_offset,
        inner_lip_mar_preset=args.inner_lip_mar_preset,
        live_mode=live_mode,
    )
    engine = RulesEngineV1(config=cfg, validate_schemas=True)
    session_uuid = normalize_session_uuid(args.session_id)
    poster = None if args.dry_run else BackendEventPoster(args.api_base_url, args.service_token)

    draft_events: list[dict[str, Any]] = []
    adapted_events: list[dict[str, Any]] = []
    failed_events: list[dict[str, Any]] = []
    stats = {
        "frames_processed": 0,
        "draft_events_emitted": 0,
        "backend_events_adapted": 0,
        "backend_events_delivered": 0,
        "backend_events_failed": 0,
    }

    def handle_emitted(events: list[dict[str, Any]]) -> None:
        for draft_ev in events:
            draft_events.append(draft_ev)
            stats["draft_events_emitted"] += 1
            payload = adapt_event_for_backend(draft_ev, session_uuid, args.session_type)
            if payload is None:
                logger.info(
                    "Skipped %s (not applicable to session_type=%s)",
                    draft_ev["event_type"],
                    args.session_type,
                )
                continue
            adapted_events.append(payload)
            stats["backend_events_adapted"] += 1
            if poster is not None:
                ok, status_code, err = poster.post_event(session_uuid, payload)
                if ok:
                    stats["backend_events_delivered"] += 1
                    logger.info("Delivered %s (HTTP %s)", payload["event_type"], status_code)
                else:
                    stats["backend_events_failed"] += 1
                    failed_events.append(payload)
                    logger.warning("Failed delivery for %s: %s", payload["event_type"], err)

    def on_record(record: dict[str, Any]) -> None:
        stats["frames_processed"] += 1
        handle_emitted(engine.process_raw_signal(record))

    if args.signals_in is not None:
        for record in load_signal_stream(args.signals_in):
            if stop.is_set():
                break
            on_record(record)
    else:
        raw_argv: list[str] = ["--model", str(args.model), "--session-id", session_uuid]
        if args.video is not None:
            raw_argv.extend(["--video", str(args.video)])
        else:
            raw_argv.extend(["--camera", str(args.camera)])
        if args.raw_output is not None:
            raw_argv.extend(["--output", str(args.raw_output)])
        else:
            raw_argv.append("--stdout")
        if args.source_id:
            raw_argv.extend(["--source-id", args.source_id])
        if args.max_frames is not None:
            raw_argv.extend(["--max-frames", str(args.max_frames)])
        if args.max_faces != 2:
            raw_argv.extend(["--max-faces", str(args.max_faces)])
        if args.yunet_model is not None:
            raw_argv.extend(["--yunet-model", str(args.yunet_model)])
        if args.blendshapes and args.raw_output is not None:
            raw_argv.append("--blendshapes")
        if args.recover_low_light:
            raw_argv.append("--recover-low-light")
        if args.synthetic:
            raw_argv.append("--synthetic")
        if args.video_start_utc:
            raw_argv.extend(["--video-start-utc", args.video_start_utc])

        raw_args = raw_signals.parse_args(raw_argv)
        if args.raw_output is None:
            raw_args.stdout = False
        raw_signals.run(raw_args, stop, on_record=on_record)

    handle_emitted(engine.flush())

    if args.draft_events_out is not None:
        args.draft_events_out.parent.mkdir(parents=True, exist_ok=True)
        with args.draft_events_out.open("w", encoding="utf-8", newline="\n") as f:
            json.dump(draft_events, f, indent=2, ensure_ascii=False)
            f.write("\n")

    if args.backend_events_out is not None:
        args.backend_events_out.parent.mkdir(parents=True, exist_ok=True)
        with args.backend_events_out.open("w", encoding="utf-8", newline="\n") as f:
            for item in adapted_events:
                f.write(json.dumps(item, ensure_ascii=False) + "\n")

    if args.failed_events_out is not None and failed_events:
        args.failed_events_out.parent.mkdir(parents=True, exist_ok=True)
        with args.failed_events_out.open("w", encoding="utf-8", newline="\n") as f:
            for item in failed_events:
                f.write(json.dumps(item, ensure_ascii=False) + "\n")

    if args.reason_logs_out is not None:
        engine.reason_logger.export_jsonl(args.reason_logs_out)

    return stats


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s | %(message)s")
    args = parse_args()
    stop = Event()
    signal.signal(signal.SIGINT, lambda *_: stop.set())
    try:
        stats = run_bridge(args, stop)
    except (OSError, ValueError, RuntimeError) as exc:
        raise SystemExit(str(exc)) from exc
    print(json.dumps(stats, ensure_ascii=False))


if __name__ == "__main__":
    main()
