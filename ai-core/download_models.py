"""Download the official models used by the local browser AI bridge."""

from __future__ import annotations

import argparse
from hashlib import sha256
from pathlib import Path
from urllib import request


MODELS = {
    "face_landmarker.task": (
        "https://storage.googleapis.com/mediapipe-models/face_landmarker/"
        "face_landmarker/float16/1/face_landmarker.task",
        "64184e229b263107bc2b804c6625db1341ff2bb731874b0bcc2fe6544e0bc9ff",
    ),
    "yolo11n.onnx": (
        "https://github.com/ultralytics/assets/releases/download/v8.3.0/yolo11n.onnx",
        "634279b40c07c6391472c51ad45b81ebc48706a9a1fe72dd3396322acd0c053b",
    ),
}


def download_model(destination: Path, url: str, expected_sha256: str) -> None:
    if destination.is_file():
        digest = sha256(destination.read_bytes()).hexdigest()
        if digest == expected_sha256:
            print(f"Already verified: {destination}")
            return
        destination.unlink()

    destination.parent.mkdir(parents=True, exist_ok=True)
    with request.urlopen(url, timeout=60) as response:
        data = response.read()
    digest = sha256(data).hexdigest()
    if digest != expected_sha256:
        raise RuntimeError(f"SHA-256 mismatch for {destination}: {digest}")
    destination.write_bytes(data)
    print(f"Downloaded and verified: {destination}")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--models-dir",
        type=Path,
        default=Path(__file__).resolve().parent / "models",
    )
    args = parser.parse_args()
    for filename, (url, digest) in MODELS.items():
        download_model(args.models_dir / filename, url, digest)


if __name__ == "__main__":
    main()
