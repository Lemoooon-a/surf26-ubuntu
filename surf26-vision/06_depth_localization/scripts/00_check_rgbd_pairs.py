"""Check whether a captured session is ready for geometry measurement."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import cv2


STEP_DIRECTORY = Path(__file__).resolve().parents[1]
PROJECT_DIRECTORY = STEP_DIRECTORY.parent
DEFAULT_SESSIONS_DIRECTORY = (
    PROJECT_DIRECTORY / "03_dataset_collection" / "data" / "sessions"
)


def parse_arguments() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Validate RGB, depth, metadata and intrinsics for one session."
    )
    parser.add_argument("session", help="Capture session name")
    parser.add_argument(
        "--sessions-dir",
        type=Path,
        default=DEFAULT_SESSIONS_DIRECTORY,
    )
    return parser.parse_args()


def main() -> None:
    args = parse_arguments()
    session_directory = args.sessions_dir.resolve() / args.session
    if not session_directory.is_dir():
        raise FileNotFoundError(f"Session not found: {session_directory}")

    metadata_paths = sorted(
        (session_directory / "metadata").glob("*.json")
    )
    problems: list[str] = []
    valid_groups = 0

    for metadata_path in metadata_paths:
        metadata = json.loads(metadata_path.read_text(encoding="utf-8"))
        stem = metadata.get("stem", metadata_path.stem)
        files = metadata.get("files", {})
        rgb_path = session_directory / files.get("rgb", f"rgb/{stem}.jpg")
        depth_path = session_directory / files.get(
            "depth",
            f"depth/{stem}.png",
        )
        if not rgb_path.exists() or not depth_path.exists():
            problems.append(f"{stem}: missing RGB or depth")
            continue
        rgb = cv2.imread(str(rgb_path), cv2.IMREAD_COLOR)
        depth = cv2.imread(str(depth_path), cv2.IMREAD_UNCHANGED)
        if rgb is None or depth is None:
            problems.append(f"{stem}: unreadable RGB or depth")
            continue
        if depth.ndim == 3 and depth.shape[2] == 1:
            depth = depth[:, :, 0]
        if depth.dtype.name != "uint16":
            problems.append(f"{stem}: depth dtype is {depth.dtype}, expected uint16")
        if rgb.shape[:2] != depth.shape[:2]:
            problems.append(
                f"{stem}: RGB {rgb.shape[:2]} and depth {depth.shape[:2]} differ"
            )
        try:
            scale = float(metadata["device"]["depth_scale_meters_per_unit"])
            intrinsics = metadata["streams"]["aligned_depth"]["intrinsics"]
            for field in ("fx", "fy", "ppx", "ppy", "width", "height"):
                float(intrinsics[field])
            if scale <= 0:
                raise ValueError("depth scale is not positive")
        except (KeyError, TypeError, ValueError) as error:
            problems.append(f"{stem}: invalid calibration metadata ({error})")
            continue
        valid_groups += 1

    print("===== RGB-D geometry readiness =====")
    print("Session:", args.session)
    print("Metadata files:", len(metadata_paths))
    print("Valid groups:", valid_groups)
    print("Problems:", len(problems))
    for problem in problems[:20]:
        print(" -", problem)
    if problems:
        raise SystemExit("FAILED: session is not ready for reliable measurement.")
    if not metadata_paths:
        raise SystemExit("FAILED: no capture metadata found.")
    print("PASSED: RGB, aligned depth, scale and intrinsics are available.")


if __name__ == "__main__":
    main()
