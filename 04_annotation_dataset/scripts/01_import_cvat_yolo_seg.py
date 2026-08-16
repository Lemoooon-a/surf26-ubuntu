"""Import a CVAT Ultralytics segmentation ZIP and pair it with local RGB files."""

from __future__ import annotations

import argparse
from collections import Counter
from datetime import datetime
import json
import math
from pathlib import Path
import re
import shutil
import zipfile


STEP_DIRECTORY = Path(__file__).resolve().parents[1]
DEFAULT_SESSION_DIRECTORY = (
    STEP_DIRECTORY.parent
    / "03_dataset_collection"
    / "data"
    / "sessions"
    / "tray01_normal_light01"
)


def parse_arguments() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Import and validate CVAT Ultralytics YOLO segmentation."
    )
    parser.add_argument("zip_path", type=Path, help="CVAT export ZIP")
    parser.add_argument(
        "--session-directory",
        type=Path,
        default=DEFAULT_SESSION_DIRECTORY,
        help="Collected RGB-D session directory",
    )
    parser.add_argument(
        "--dataset-name",
        default="mushroom_pilot_v1",
        help="Output dataset directory name",
    )
    return parser.parse_args()


def parse_class_names(data_yaml: str) -> dict[int, str]:
    names: dict[int, str] = {}
    in_names = False
    for line in data_yaml.splitlines():
        if line.strip() == "names:":
            in_names = True
            continue
        if in_names:
            match = re.match(r"^\s+(\d+):\s*(.+?)\s*$", line)
            if match:
                value = match.group(2).strip().strip("'\"")
                names[int(match.group(1))] = value
            elif line.strip() and not line.startswith((" ", "\t")):
                break
    if not names:
        raise ValueError("Could not read class names from data.yaml")
    return names


def polygon_area(coordinates: list[float]) -> float:
    points = list(zip(coordinates[0::2], coordinates[1::2]))
    return abs(
        sum(
            x1 * y2 - x2 * y1
            for (x1, y1), (x2, y2) in zip(points, points[1:] + points[:1])
        )
    ) / 2.0


def validate_label_text(
    label_text: str,
    label_name: str,
    class_names: dict[int, str],
) -> tuple[int, list[int], list[str]]:
    instance_count = 0
    point_counts: list[int] = []
    errors: list[str] = []
    for line_number, raw_line in enumerate(label_text.splitlines(), start=1):
        line = raw_line.strip()
        if not line:
            continue
        tokens = line.split()
        if len(tokens) < 7 or (len(tokens) - 1) % 2 != 0:
            errors.append(
                f"{label_name}:{line_number}: expected class plus at least "
                "3 coordinate pairs"
            )
            continue
        try:
            class_id = int(tokens[0])
            coordinates = [float(value) for value in tokens[1:]]
        except ValueError:
            errors.append(f"{label_name}:{line_number}: non-numeric value")
            continue
        if class_id not in class_names:
            errors.append(
                f"{label_name}:{line_number}: unknown class {class_id}"
            )
        if not all(math.isfinite(value) for value in coordinates):
            errors.append(
                f"{label_name}:{line_number}: non-finite coordinate"
            )
        if not all(0.0 <= value <= 1.0 for value in coordinates):
            errors.append(
                f"{label_name}:{line_number}: coordinate outside [0, 1]"
            )
        if polygon_area(coordinates) <= 1e-8:
            errors.append(
                f"{label_name}:{line_number}: polygon area is zero"
            )
        instance_count += 1
        point_counts.append(len(coordinates) // 2)
    return instance_count, point_counts, errors


def main() -> None:
    args = parse_arguments()
    zip_path = args.zip_path.resolve()
    session_directory = args.session_directory.resolve()
    rgb_source = session_directory / "rgb"
    if not zip_path.exists():
        raise FileNotFoundError(zip_path)
    if not rgb_source.exists():
        raise FileNotFoundError(rgb_source)

    dataset_directory = STEP_DIRECTORY / "datasets" / args.dataset_name
    images_all = dataset_directory / "images" / "all"
    labels_all = dataset_directory / "labels" / "all"
    incoming_directory = STEP_DIRECTORY / "incoming"
    reports_directory = dataset_directory / "reports"
    for directory in (
        images_all,
        labels_all,
        incoming_directory,
        reports_directory,
    ):
        directory.mkdir(parents=True, exist_ok=True)

    archive_copy = incoming_directory / zip_path.name
    if archive_copy.resolve() != zip_path:
        shutil.copy2(zip_path, archive_copy)

    rgb_paths = sorted(rgb_source.glob("*.jpg"))
    if not rgb_paths:
        raise RuntimeError(f"No JPG images found in {rgb_source}")

    label_members: dict[str, str] = {}
    all_point_counts: list[int] = []
    all_errors: list[str] = []
    total_instances = 0
    with zipfile.ZipFile(zip_path) as archive:
        member_names = set(archive.namelist())
        if "data.yaml" not in member_names:
            raise ValueError("CVAT archive has no data.yaml")
        data_yaml = archive.read("data.yaml").decode("utf-8-sig")
        class_names = parse_class_names(data_yaml)
        for member_name in member_names:
            if (
                member_name.startswith("labels/")
                and member_name.lower().endswith(".txt")
            ):
                stem = Path(member_name).stem
                if stem in label_members:
                    raise ValueError(f"Duplicate label stem in ZIP: {stem}")
                label_members[stem] = member_name

        positive_images = 0
        negative_images = 0
        for rgb_path in rgb_paths:
            destination_image = images_all / rgb_path.name
            shutil.copy2(rgb_path, destination_image)
            destination_label = labels_all / f"{rgb_path.stem}.txt"
            member_name = label_members.get(rgb_path.stem)
            if member_name is None:
                label_text = ""
                negative_images += 1
            else:
                label_text = archive.read(member_name).decode("utf-8-sig")
                positive_images += 1
            destination_label.write_text(label_text, encoding="utf-8")
            instance_count, point_counts, errors = validate_label_text(
                label_text,
                destination_label.name,
                class_names,
            )
            total_instances += instance_count
            all_point_counts.extend(point_counts)
            all_errors.extend(errors)

    rgb_stems = {path.stem for path in rgb_paths}
    unmatched_labels = sorted(set(label_members) - rgb_stems)
    if unmatched_labels:
        all_errors.append(
            "Labels without local RGB: " + ", ".join(unmatched_labels[:20])
        )

    report = {
        "schema_version": 1,
        "created_at": datetime.now().astimezone().isoformat(timespec="seconds"),
        "dataset_name": args.dataset_name,
        "source_zip": str(zip_path),
        "source_session": str(session_directory),
        "class_names": class_names,
        "images": len(rgb_paths),
        "positive_images": positive_images,
        "negative_images": negative_images,
        "instances": total_instances,
        "polygon_points": {
            "minimum": min(all_point_counts, default=0),
            "maximum": max(all_point_counts, default=0),
            "histogram": dict(Counter(all_point_counts)),
        },
        "errors": all_errors,
        "status": "PASSED" if not all_errors else "FAILED",
        "note": (
            "This is a single-session pilot dataset. It can validate the "
            "pipeline, but its random split cannot measure deployment "
            "generalization."
        ),
    }
    report_path = reports_directory / "import_report.json"
    report_path.write_text(
        json.dumps(report, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )

    print("===== CVAT import report =====")
    print(f"Classes: {class_names}")
    print(f"Images: {len(rgb_paths)}")
    print(f"Positive images: {positive_images}")
    print(f"Negative images: {negative_images}")
    print(f"Instances: {total_instances}")
    if all_point_counts:
        print(
            f"Polygon points min/max: "
            f"{min(all_point_counts)}/{max(all_point_counts)}"
        )
    print(f"Status: {report['status']}")
    print(f"Report: {report_path}")
    if all_errors:
        for error in all_errors[:30]:
            print(f"  - {error}")
        raise SystemExit(1)


if __name__ == "__main__":
    main()
