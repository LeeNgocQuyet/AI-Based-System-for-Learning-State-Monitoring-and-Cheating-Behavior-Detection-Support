"""Reproducible AI Core 2.0.0 demo packager and verifier (Task T29)."""

from __future__ import annotations

import argparse
from collections import Counter
import csv
from hashlib import sha256
from importlib.metadata import version
import json
from pathlib import Path
import platform
import shutil
import site
import subprocess
import sys
from time import perf_counter
from typing import Any
from zipfile import ZIP_DEFLATED, ZipFile

import cv2
import numpy as np

try:
    from jsonschema import Draft202012Validator, FormatChecker
except ImportError:
    user_site = site.getusersitepackages()
    if user_site and user_site not in sys.path:
        sys.path.append(user_site)
    from jsonschema import Draft202012Validator, FormatChecker

AI_CORE_DIR = Path(__file__).resolve().parent
REPO_ROOT = AI_CORE_DIR.parent

EXPECTED_MODEL_SHA256 = "64184e229b263107bc2b804c6625db1341ff2bb731874b0bcc2fe6544e0bc9ff"

PACKAGE_FILES = (
    "ai-core/README.md",
    "ai-core/method.md",
    "ai-core/raw-signals.md",
    "ai-core/raw_signals.py",
    "ai-core/live_bridge.py",
    "ai-core/extract_t22_signals.py",
    "ai-core/package_demo.py",
    "ai-core/test_ai_core.py",
    "ai-core/evaluate_pose.py",
    "ai-core/requirements-t03.txt",
    "ai-core/t03_poc.py",
    "ai-core/t03_fixture.py",
    "ai-core/t03-report.md",
    "docs/data-governance.md",
    "shared/schemas/README.md",
    "shared/schemas/raw-signals.schema.json",
    "shared/schemas/event.schema.json",
    "shared/examples/README.md",
    "shared/examples/raw-signals.sample.json",
    "shared/examples/raw-signals.sample.jsonl",
    "shared/examples/raw-signals.unavailable.json",
    "shared/examples/event.sample.json",
    "shared/examples/event.browser.json",
)


def read_jsonl(path: Path) -> list[dict[str, Any]]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def copy_lf_normalized(src: Path, dst: Path) -> None:
    dst.parent.mkdir(parents=True, exist_ok=True)
    raw = src.read_bytes()
    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError:
        shutil.copyfile(src, dst)
        return
    normalized = text.replace("\r\n", "\n")
    if not normalized.endswith("\n"):
        normalized += "\n"
    dst.write_bytes(normalized.encode("utf-8"))


def write_blank_clip(target: Path, frames: int = 30, size: tuple[int, int] = (640, 480), fps: int = 30) -> None:
    writer = cv2.VideoWriter(str(target), cv2.VideoWriter_fourcc(*"MJPG"), fps, size)
    if not writer.isOpened():
        raise RuntimeError(f"Could not open VideoWriter for {target}")
    try:
        black_frame = np.zeros((size[1], size[0], 3), np.uint8)
        for _ in range(frames):
            writer.write(black_frame)
    finally:
        writer.release()


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--model",
        type=Path,
        default=REPO_ROOT / "ai-core" / "results" / "t03" / "face_landmarker.task",
        help="Path to MediaPipe FaceLandmarker float16 v1 .task model",
    )
    parser.add_argument(
        "--fixture",
        type=Path,
        default=REPO_ROOT / "ai-core" / "results" / "t03" / "fixture.avi",
        help="Optional T03 240-frame synthetic fixture for throughput benchmark",
    )
    parser.add_argument(
        "--work-dir",
        type=Path,
        default=REPO_ROOT / "ai-core" / "results" / "t29-package",
        help="Working directory for staging, verification, and final ZIP archive",
    )
    parser.add_argument("--overwrite", action="store_true", help="Replace existing --work-dir")
    parser.add_argument("--skip-model-hash-check", action="store_true")
    args = parser.parse_args(argv)
    if not args.model.is_file():
        parser.error(f"Model file not found: {args.model}")
    return args


def build_demo_package(args: argparse.Namespace) -> tuple[Path, str, dict[str, Any]]:
    if args.work_dir.exists():
        if not args.overwrite:
            raise FileExistsError(f"Work directory exists: {args.work_dir} (use --overwrite)")
        shutil.rmtree(args.work_dir)

    digest = sha256(args.model.read_bytes()).hexdigest()
    if not args.skip_model_hash_check and digest != EXPECTED_MODEL_SHA256:
        raise ValueError(f"Unexpected model SHA-256: {digest} != {EXPECTED_MODEL_SHA256}")

    stage = args.work_dir / "staging"
    stage.mkdir(parents=True)
    for rel_name in PACKAGE_FILES:
        src = REPO_ROOT / rel_name
        if not src.is_file():
            raise FileNotFoundError(f"Missing required package file: {rel_name}")
        copy_lf_normalized(src, stage / rel_name)

    demo_dir = stage / "demo"
    demo_dir.mkdir()
    blank_clip = demo_dir / "blank.avi"
    write_blank_clip(blank_clip)

    cli = [sys.executable, "ai-core/raw_signals.py"]
    ver_out = subprocess.check_output([*cli, "--version"], cwd=stage, text=True).strip()
    if ver_out != "AI Core 2.0.0":
        raise RuntimeError(f"Unexpected CLI version string: {ver_out}")

    missing_check = subprocess.run(
        [*cli, "--video", "missing.avi", "--model", str(args.model.resolve()), "--output", "missing"],
        cwd=stage,
        capture_output=True,
    )
    if missing_check.returncode != 2:
        raise RuntimeError(f"Expected exit code 2 on missing video, got {missing_check.returncode}")

    validator = Draft202012Validator(
        json.loads((stage / "shared/schemas/raw-signals.schema.json").read_text(encoding="utf-8")),
        format_checker=FormatChecker(),
    )

    summary: dict[str, Any] = {
        "module_version": "2.0.0",
        "python": platform.python_version(),
        "platform": platform.platform(),
        "processor": platform.processor(),
        "model_sha256": digest,
        "dependencies": {
            name: version(name) for name in ("mediapipe", "opencv-contrib-python", "numpy")
        },
        "measurement": "One end-to-end run per fixture, including process startup and model loading",
        "runs": {},
    }

    fixtures_to_run: list[tuple[str, Path, dict[int, int]]] = [("blank", blank_clip, {0: 30})]
    if args.fixture is not None and args.fixture.is_file():
        fixtures_to_run.append(("t03-fixture", args.fixture.resolve(), {0: 30, 1: 210}))

    for run_name, clip_path, expected_counts in fixtures_to_run:
        run_out = args.work_dir / run_name
        started = perf_counter()
        subprocess.run(
            [
                *cli,
                "--video", str(clip_path),
                "--model", str(args.model.resolve()),
                "--output", str(run_out),
                "--blendshapes",
                "--synthetic",
                "--video-start-utc", "2026-01-01T00:00:00Z",
            ],
            cwd=stage,
            check=True,
        )
        elapsed = perf_counter() - started
        rows = read_jsonl(run_out / "raw-signals.jsonl")
        failures = read_jsonl(run_out / "failure-cases.jsonl")
        with (run_out / "blendshapes.csv").open(newline="", encoding="utf-8") as scores_file:
            diagnostic = list(csv.DictReader(scores_file))

        expected_total = sum(expected_counts.values())
        if not (len(rows) == len(diagnostic) == expected_total):
            raise RuntimeError(f"Frame count mismatch for {run_name}: {len(rows)} vs {expected_total}")
        counts = Counter(row["measurements"]["face_count"] for row in rows)
        if counts != expected_counts:
            raise RuntimeError(f"Face count histogram mismatch for {run_name}: {counts} != {expected_counts}")
        if len(failures) != expected_counts[0]:
            raise RuntimeError(f"Failure record count mismatch for {run_name}: {len(failures)}")

        for seq, (row, score) in enumerate(zip(rows, diagnostic, strict=True)):
            validator.validate(row)
            if row["sequence"] != seq or int(score["sequence"]) != seq:
                raise RuntimeError(f"Sequence mismatch at {seq}")
            if row["offset_ms"] != int(score["offset_ms"]):
                raise RuntimeError(f"Offset mismatch at {seq}")
            if seq > 0 and rows[seq - 1]["offset_ms"] >= row["offset_ms"]:
                raise RuntimeError(f"Non-monotonic offset_ms at {seq}")
            if row["measurements"]["face_count"] == 0:
                if row["quality"] != "degraded" or row["measurements"]["head_pose_deg"] is not None:
                    raise RuntimeError(f"Invalid degraded zero-face invariants at {seq}")

        summary["runs"][run_name] = {
            "resolution": "640x480",
            "input_fps": 30,
            "frames": len(rows),
            "pose_frames": sum(row["measurements"]["head_pose_deg"] is not None for row in rows),
            "face_count_histogram": dict(sorted(counts.items())),
            "failure_log_records": len(failures),
            "elapsed_seconds": round(elapsed, 3),
            "end_to_end_fps": round(len(rows) / elapsed, 2),
        }
        if run_name == "blank":
            shutil.copytree(run_out, demo_dir / "blank-output")

    for row in read_jsonl(stage / "shared/examples/raw-signals.sample.jsonl"):
        validator.validate(row)

    (demo_dir / "benchmark.json").write_bytes(
        (json.dumps(summary, indent=2) + "\n").encode("utf-8")
    )

    bundle = args.work_dir / "ai-core-2.0.0-demo.zip"
    with ZipFile(bundle, "x", ZIP_DEFLATED) as archive:
        for path in sorted(stage.rglob("*")):
            if path.is_file() and "__pycache__" not in path.parts:
                archive.write(path, path.relative_to(stage).as_posix())

    expected_members = set(PACKAGE_FILES) | {
        "demo/blank.avi",
        "demo/benchmark.json",
        "demo/blank-output/raw-signals.jsonl",
        "demo/blank-output/failure-cases.jsonl",
        "demo/blank-output/blendshapes.csv",
    }
    with ZipFile(bundle) as archive:
        if archive.testzip() is not None:
            raise RuntimeError("Corrupted ZIP archive detected")
        if set(archive.namelist()) != expected_members:
            raise RuntimeError(f"ZIP manifest mismatch: {set(archive.namelist()) ^ expected_members}")
        archive.extractall(args.work_dir / "verified")

    zip_sha256 = sha256(bundle.read_bytes()).hexdigest()
    return bundle, zip_sha256, summary


def main() -> None:
    args = parse_args()
    try:
        bundle, zip_sha256, summary = build_demo_package(args)
    except (OSError, ValueError, RuntimeError) as exc:
        raise SystemExit(str(exc)) from exc
    print(json.dumps(summary, indent=2))
    print(f"ZIP: {bundle} | SHA-256: {zip_sha256}")


if __name__ == "__main__":
    main()
