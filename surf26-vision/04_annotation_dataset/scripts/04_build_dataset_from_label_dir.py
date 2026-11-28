"""Build a validated YOLO segmentation dataset from a label directory.

CVAT commonly omits empty TXT files for negative images. This importer uses
the capture manifest to add an empty label only when the image was explicitly
captured as a negative. Unlabelled positive captures are excluded instead of
being silently converted into background examples.
"""

from __future__ import annotations

import argparse
import csv
from datetime import datetime
import json
import math
from pathlib import Path
import shutil
from typing import Any


STEP_DIRECTORY = Path(__file__).resolve().parents[1]
DEFAULT_SESSION_DIRECTORY = (
    STEP_DIRECTORY.parent
    / "03_dataset_collection"
    / "data"
    / "sessions"
    / "tray01_normal_light01_20260804"
)


def parse_arguments() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Build a dataset from YOLO segmentation TXT labels."
    )
    parser.add_argument("labels_directory", type=Path)
    parser.add_argument(
        "--session-directory",
        type=Path,
        default=DEFAULT_SESSION_DIRECTORY,
    )
    parser.add_argument(
        "--dataset-name",
        default="mushroom_formal_v2",
    )
    return parser.parse_args()


def polygon_area(coordinates: list[float]) -> float:
    points = list(zip(coordinates[0::2], coordinates[1::2]))
    return abs(
        sum(
            x1 * y2 - x2 * y1
            for (x1, y1), (x2, y2) in zip(
                points,
                points[1:] + points[:1],
            )
        )
    ) / 2.0


def validate_label_text(text: str, label_name: str) -> tuple[int, list[str]]:
    instances = 0
    errors: list[str] = []
    for line_number, raw_line in enumerate(text.splitlines(), start=1):
        tokens = raw_line.strip().split()
        if not tokens:
            continue
        if len(tokens) < 7 or (len(tokens) - 1) % 2:
            errors.append(
                f"{label_name}:{line_number}: expected class plus at least "
                "three coordinate pairs"
            )
            continue
        try:
            class_id = int(tokens[0])
            coordinates = [float(value) for value in tokens[1:]]
        except ValueError:
            errors.append(f"{label_name}:{line_number}: non-numeric value")
            continue
        if class_id != 0:
            errors.append(
                f"{label_name}:{line_number}: expected class 0, got {class_id}"
            )
        if not all(math.isfinite(value) for value in coordinates):
            errors.append(f"{label_name}:{line_number}: non-finite coordinate")
        if not all(0.0 <= value <= 1.0 for value in coordinates):
            errors.append(
                f"{label_name}:{line_number}: coordinate outside [0, 1]"
            )
        if polygon_area(coordinates) <= 1e-8:
            errors.append(f"{label_name}:{line_number}: zero-area polygon")
        instances += 1
    return instances, errors


def main() -> None:
    args = parse_arguments()
    labels_directory = args.labels_directory.resolve()
    session_directory = args.session_directory.resolve()
    manifest_path = session_directory / "manifest.csv"
    if not labels_directory.is_dir():
        raise FileNotFoundError(labels_directory)
    if not manifest_path.exists():
        raise FileNotFoundError(manifest_path)

    label_paths = sorted(labels_directory.rglob("*.txt"))
    if not label_paths:
        raise FileNotFoundError(f"No TXT labels in {labels_directory}")
    labels_by_stem: dict[str, Path] = {}
    for path in label_paths:
        if path.stem in labels_by_stem:
            raise ValueError(f"Duplicate label stem: {path.stem}")
        labels_by_stem[path.stem] = path

    with manifest_path.open(encoding="utf-8-sig", newline="") as handle:
        rows = list(csv.DictReader(handle))
    rows_by_stem = {row["stem"]: row for row in rows}
    unmatched_labels = sorted(set(labels_by_stem) - set(rows_by_stem))
    if unmatched_labels:
        raise ValueError(
            "Labels without a manifest image: " + ", ".join(unmatched_labels[:20])
        )

    included: list[tuple[dict[str, str], str]] = []
    excluded_unlabelled_positives: list[str] = []
    manifest_disagreements: list[dict[str, str]] = []
    errors: list[str] = []
    total_instances = 0
    positive_images = 0
    negative_images = 0

    for row in rows:
        stem = row["stem"]
        label_path = labels_by_stem.get(stem)
        if label_path is not None:
            label_text = label_path.read_text(encoding="utf-8-sig")
            instance_count, label_errors = validate_label_text(
                label_text,
                label_path.name,
            )
            errors.extend(label_errors)
            total_instances += instance_count
            if instance_count:
                positive_images += 1
                if row["sample_type"] == "negative":
                    manifest_disagreements.append(
                        {
                            "stem": stem,
                            "manifest_sample_type": "negative",
                            "annotation_result": "positive",
                        }
                    )
            else:
                negative_images += 1
            included.append((row, label_text))
        elif row["sample_type"] == "negative":
            included.append((row, ""))
            negative_images += 1
        else:
            excluded_unlabelled_positives.append(stem)

    if errors:
        for error in errors[:30]:
            print(error)
        raise SystemExit(f"FAILED: {len(errors)} invalid label entries")

    dataset_directory = STEP_DIRECTORY / "datasets" / args.dataset_name
    if dataset_directory.exists():
        raise FileExistsError(
            f"Dataset already exists; refusing to overwrite: {dataset_directory}"
        )
    images_all = dataset_directory / "images" / "all"
    labels_all = dataset_directory / "labels" / "all"
    reports_directory = dataset_directory / "reports"
    for directory in (images_all, labels_all, reports_directory):
        directory.mkdir(parents=True, exist_ok=False)

    for row, label_text in included:
        source_image = session_directory / row["rgb_file"]
        if not source_image.exists():
            raise FileNotFoundError(source_image)
        shutil.copy2(source_image, images_all / source_image.name)
        (labels_all / f"{row['stem']}.txt").write_text(
            label_text,
            encoding="utf-8",
        )

    report: dict[str, Any] = {
        "schema_version": 1,
        "created_at": datetime.now().astimezone().isoformat(timespec="seconds"),
        "dataset_name": args.dataset_name,
        "source_session": str(session_directory),
        "source_labels_directory": str(labels_directory),
        "class_names": {"0": "mushroom"},
        "images": len(included),
        "positive_images": positive_images,
        "negative_images": negative_images,
        "instances": total_instances,
        "excluded_unlabelled_positive_images": excluded_unlabelled_positives,
        "manifest_annotation_disagreements": manifest_disagreements,
        "status": "PASSED",
        "note": (
            "Labels override the capture-time sample type. Missing labels are "
            "treated as empty only for manifest negatives."
        ),
    }
    report_path = reports_directory / "import_report.json"
    report_path.write_text(
        json.dumps(report, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )

    print("===== Label-directory import report =====")
    print(f"Dataset: {args.dataset_name}")
    print(f"Images: {len(included)}")
    print(f"Positive images: {positive_images}")
    print(f"Negative images: {negative_images}")
    print(f"Instances: {total_instances}")
    print(
        "Excluded unlabelled positives: "
        f"{len(excluded_unlabelled_positives)}"
    )
    print(f"Status: PASSED")
    print(f"Report: {report_path}")


if __name__ == "__main__":
    main()
