"""Batch raw-signal extractor formatted for Event Engine T22 evaluation (`<signals_dir>/<clip_id>.jsonl`)."""

from __future__ import annotations

import argparse
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
import shutil
import site
import sys
from threading import Event
from time import perf_counter
from typing import Any

AI_CORE_DIR = Path(__file__).resolve().parent
REPO_ROOT = AI_CORE_DIR.parent
if str(AI_CORE_DIR) not in sys.path:
    sys.path.insert(0, str(AI_CORE_DIR))

import raw_signals  # noqa: E402

try:
    from jsonschema import Draft202012Validator, FormatChecker
    HAS_JSONSCHEMA = True
except ImportError:
    user_site = site.getusersitepackages()
    if user_site and user_site not in sys.path:
        sys.path.append(user_site)
    try:
        from jsonschema import Draft202012Validator, FormatChecker
        HAS_JSONSCHEMA = True
    except ImportError:
        HAS_JSONSCHEMA = False

DEFAULT_SPLIT_CONFIG = REPO_ROOT / "docs" / "evaluation" / "evaluation-split.json"
DEFAULT_RAW_SCHEMA = REPO_ROOT / "shared" / "schemas" / "raw-signals.schema.json"
VIDEO_EXTENSIONS = (".mp4", ".avi", ".webm", ".mkv", ".mov")


def discover_clips(
    explicit_pairs: list[str],
    videos_dir: Path | None,
    split_config_path: Path,
    split_filter: str,
) -> dict[str, Path]:
    resolved: dict[str, Path] = {}

    for item in explicit_pairs:
        if "=" not in item:
            raise ValueError(f"Expected CLIP_ID=VIDEO_PATH format, got: {item}")
        clip_id, raw_path = item.split("=", 1)
        clip_id = clip_id.strip()
        video_path = Path(raw_path.strip())
        if not clip_id or not video_path.is_file():
            raise ValueError(f"Invalid clip_id or missing video file: {item}")
        resolved[clip_id] = video_path

    if videos_dir is not None:
        if not videos_dir.is_dir():
            raise ValueError(f"--videos-dir is not a directory: {videos_dir}")
        allowed_clips: set[str] | None = None
        if split_config_path.is_file():
            cfg = json.loads(split_config_path.read_text(encoding="utf-8"))
            splits = cfg.get("splits", {})
            if split_filter == "all":
                allowed_clips = {cid for s in splits.values() for cid in s.get("clip_ids", [])}
            elif split_filter in splits:
                allowed_clips = set(splits[split_filter].get("clip_ids", []))

        for entry in sorted(videos_dir.iterdir()):
            if not entry.is_file() or entry.suffix.lower() not in VIDEO_EXTENSIONS:
                continue
            clip_id = entry.stem
            if allowed_clips is not None and clip_id not in allowed_clips:
                continue
            resolved.setdefault(clip_id, entry)

    return resolved


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--clip",
        action="append",
        default=[],
        metavar="CLIP_ID=VIDEO_PATH",
        help="Explicit mapping from evaluation clip_id to local video file (repeatable)",
    )
    parser.add_argument("--videos-dir", type=Path, help="Directory containing <clip_id>.<ext> videos")
    parser.add_argument("--split-config", type=Path, default=DEFAULT_SPLIT_CONFIG)
    parser.add_argument("--split", choices=("tune_dev", "final_test", "all"), default="all")
    parser.add_argument("--model", type=Path, required=True, help="MediaPipe FaceLandmarker .task file")
    parser.add_argument("--yunet-model", type=Path, help="Optional YuNet ONNX model")
    parser.add_argument(
        "--signals-dir",
        type=Path,
        default=REPO_ROOT / "data" / "ai-signals",
        help="Target directory expected by event-engine/evaluate_t22_report.py",
    )
    parser.add_argument("--max-frames", type=int)
    parser.add_argument("--recover-low-light", action="store_true")
    parser.add_argument("--blendshapes", action="store_true")
    parser.add_argument("--synthetic", action="store_true")
    parser.add_argument("--overwrite", action="store_true", help="Overwrite existing <clip_id>.jsonl outputs")

    args = parser.parse_args(argv)
    if not args.model.is_file():
        parser.error("--model must be an existing .task file")
    if args.yunet_model is not None and not args.yunet_model.is_file():
        parser.error("--yunet-model must be an existing ONNX file")
    if not args.clip and args.videos_dir is None:
        parser.error("Provide at least one --clip CLIP_ID=PATH or --videos-dir")
    return args


def extract_all(args: argparse.Namespace) -> dict[str, Any]:
    clips = discover_clips(args.clip, args.videos_dir, args.split_config, args.split)
    if not clips:
        raise ValueError("No matching evaluation clips found to extract")

    args.signals_dir.mkdir(parents=True, exist_ok=True)
    diagnostics_root = args.signals_dir / "diagnostics"
    diagnostics_root.mkdir(parents=True, exist_ok=True)

    validator = None
    if HAS_JSONSCHEMA and DEFAULT_RAW_SCHEMA.is_file():
        schema = json.loads(DEFAULT_RAW_SCHEMA.read_text(encoding="utf-8"))
        validator = Draft202012Validator(schema, format_checker=FormatChecker())

    stop = Event()
    manifest: dict[str, Any] = {
        "module_version": "2.0.0",
        "recover_low_light": bool(args.recover_low_light),
        "yunet_enabled": args.yunet_model is not None,
        "schema_validated": validator is not None,
        "clips": {},
    }

    for clip_id, video_path in sorted(clips.items()):
        target_jsonl = args.signals_dir / f"{clip_id}.jsonl"
        diag_dir = diagnostics_root / clip_id

        if (target_jsonl.exists() or diag_dir.exists()) and not args.overwrite:
            raise FileExistsError(
                f"Output already exists for clip '{clip_id}' ({target_jsonl}); pass --overwrite to replace"
            )
        if diag_dir.exists():
            shutil.rmtree(diag_dir)
        if target_jsonl.exists():
            target_jsonl.unlink()

        raw_argv = [
            "--video", str(video_path),
            "--model", str(args.model),
            "--output", str(diag_dir),
            "--session-id", clip_id,
            "--source-id", clip_id,
        ]
        if args.yunet_model is not None:
            raw_argv.extend(["--yunet-model", str(args.yunet_model)])
        if args.max_frames is not None:
            raw_argv.extend(["--max-frames", str(args.max_frames)])
        if args.recover_low_light:
            raw_argv.append("--recover-low-light")
        if args.blendshapes:
            raw_argv.append("--blendshapes")
        if args.synthetic:
            raw_argv.append("--synthetic")

        started = perf_counter()
        raw_args = raw_signals.parse_args(raw_argv)
        raw_signals.run(raw_args, stop)
        elapsed = perf_counter() - started

        emitted_file = diag_dir / "raw-signals.jsonl"
        shutil.copyfile(emitted_file, target_jsonl)

        rows = [
            json.loads(line)
            for line in target_jsonl.read_text(encoding="utf-8").splitlines()
            if line.strip()
        ]
        if validator is not None:
            for row in rows:
                validator.validate(row)

        qualities = Counter(row["quality"] for row in rows)
        pose_frames = sum(row["measurements"]["head_pose_deg"] is not None for row in rows)
        duration_ms = rows[-1]["offset_ms"] if rows else 0

        manifest["clips"][clip_id] = {
            "signals_file": target_jsonl.name,
            "sha256": sha256(target_jsonl.read_bytes()).hexdigest(),
            "frames": len(rows),
            "duration_ms": duration_ms,
            "pose_frames": pose_frames,
            "quality_counts": dict(sorted(qualities.items())),
            "elapsed_seconds": round(elapsed, 3),
            "end_to_end_fps": round(len(rows) / elapsed, 2) if elapsed > 0 else None,
        }

    manifest_path = args.signals_dir / "extraction-manifest.json"
    with manifest_path.open("w", encoding="utf-8", newline="\n") as f:
        json.dump(manifest, f, indent=2, ensure_ascii=False)
        f.write("\n")

    return manifest


def main() -> None:
    args = parse_args()
    try:
        manifest = extract_all(args)
    except (OSError, ValueError, RuntimeError) as exc:
        raise SystemExit(str(exc)) from exc
    print(f"Extracted {len(manifest['clips'])} clip(s) into {args.signals_dir}")


if __name__ == "__main__":
    main()
