"""Check that a collected session contains valid and complete RGB-D groups."""

from __future__ import annotations

import argparse
import csv
from pathlib import Path
import statistics
import sys

import cv2
import numpy as np


STEP_DIRECTORY = Path(__file__).resolve().parents[1]
SESSIONS_DIRECTORY = STEP_DIRECTORY / "data" / "sessions"


def parse_arguments() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Inspect one RGB-D session.")
    parser.add_argument("session", help="Session directory name")
    return parser.parse_args()


def read_manifest(path: Path) -> list[dict[str, str]]:
    with path.open("r", newline="", encoding="utf-8-sig") as handle:
        return list(csv.DictReader(handle))


def main() -> None:
    args = parse_arguments()
    session_directory = SESSIONS_DIRECTORY / args.session
    manifest_path = session_directory / "manifest.csv"
    if not manifest_path.exists():
        raise FileNotFoundError(f"Manifest not found: {manifest_path}")

    rows = read_manifest(manifest_path)
    errors: list[str] = []
    sharpness_values: list[float] = []
    valid_depth_values: list[float] = []
    sample_counts: dict[str, int] = {}
    seen_stems: set[str] = set()

    for row_number, row in enumerate(rows, start=2):
        stem = row["stem"]
        if stem in seen_stems:
            errors.append(f"row {row_number}: duplicate stem {stem}")
        seen_stems.add(stem)
        sample_type = row.get("sample_type", "unknown")
        sample_counts[sample_type] = sample_counts.get(sample_type, 0) + 1

        file_paths = {
            key: session_directory / row[column]
            for key, column in {
                "rgb": "rgb_file",
                "depth": "depth_file",
                "depth_visual": "depth_visual_file",
                "metadata": "metadata_file",
            }.items()
        }
        for file_type, path in file_paths.items():
            if not path.exists():
                errors.append(
                    f"row {row_number}: missing {file_type}: {path.name}"
                )

        if file_paths["rgb"].exists() and file_paths["depth"].exists():
            rgb = cv2.imread(str(file_paths["rgb"]), cv2.IMREAD_COLOR)
            depth = cv2.imread(
                str(file_paths["depth"]), cv2.IMREAD_UNCHANGED
            )
            if rgb is None:
                errors.append(f"row {row_number}: unreadable RGB")
            if depth is None:
                errors.append(f"row {row_number}: unreadable depth")
            if rgb is not None and depth is not None:
                if rgb.shape[:2] != depth.shape[:2]:
                    errors.append(
                        f"row {row_number}: RGB/depth dimensions differ "
                        f"{rgb.shape[:2]} vs {depth.shape[:2]}"
                    )
                if depth.dtype != np.uint16:
                    errors.append(
                        f"row {row_number}: depth dtype is {depth.dtype}, "
                        "expected uint16"
                    )

        try:
            sharpness_values.append(float(row["sharpness_laplacian"]))
            valid_depth_values.append(float(row["valid_depth_ratio"]))
        except (KeyError, TypeError, ValueError):
            errors.append(f"row {row_number}: invalid quality values")

    print("===== Session inspection =====")
    print(f"Session: {args.session}")
    print(f"Manifest captures: {len(rows)}")
    print(f"Sample types: {sample_counts}")
    if sharpness_values:
        print(
            "Sharpness min/median/max: "
            f"{min(sharpness_values):.1f} / "
            f"{statistics.median(sharpness_values):.1f} / "
            f"{max(sharpness_values):.1f}"
        )
    if valid_depth_values:
        print(
            "Valid depth min/median/max: "
            f"{min(valid_depth_values) * 100:.1f}% / "
            f"{statistics.median(valid_depth_values) * 100:.1f}% / "
            f"{max(valid_depth_values) * 100:.1f}%"
        )

    if errors:
        print(f"\nFAILED: {len(errors)} problem(s)")
        for error in errors[:30]:
            print(f"  - {error}")
        if len(errors) > 30:
            print(f"  ... and {len(errors) - 30} more")
        sys.exit(1)
    print("\nPASSED: every manifest row has a complete, readable RGB-D group.")


if __name__ == "__main__":
    main()
