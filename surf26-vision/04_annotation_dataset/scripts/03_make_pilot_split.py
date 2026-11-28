"""Create a deterministic stratified pilot split from a single session."""

from __future__ import annotations

import argparse
from collections import defaultdict
import json
from pathlib import Path
import random
import shutil


STEP_DIRECTORY = Path(__file__).resolve().parents[1]


def parse_arguments() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Create pilot YOLO data split.")
    parser.add_argument("--dataset-name", default="mushroom_pilot_v1")
    parser.add_argument("--seed", type=int, default=26)
    return parser.parse_args()


def allocate(items: list[Path], rng: random.Random) -> dict[str, list[Path]]:
    shuffled = list(items)
    rng.shuffle(shuffled)
    total = len(shuffled)
    validation_count = max(1, round(total * 0.10)) if total >= 3 else 0
    test_count = max(1, round(total * 0.10)) if total >= 3 else 0
    train_count = total - validation_count - test_count
    return {
        "train": shuffled[:train_count],
        "val": shuffled[train_count : train_count + validation_count],
        "test": shuffled[train_count + validation_count :],
    }


def main() -> None:
    args = parse_arguments()
    dataset_directory = STEP_DIRECTORY / "datasets" / args.dataset_name
    images_all = dataset_directory / "images" / "all"
    labels_all = dataset_directory / "labels" / "all"
    image_paths = sorted(images_all.glob("*.jpg"))
    if not image_paths:
        raise FileNotFoundError(f"No images in {images_all}")

    groups: dict[str, list[Path]] = defaultdict(list)
    for image_path in image_paths:
        label_path = labels_all / f"{image_path.stem}.txt"
        group = "positive" if label_path.stat().st_size > 0 else "negative"
        groups[group].append(image_path)

    rng = random.Random(args.seed)
    assignments: dict[str, list[Path]] = {
        "train": [],
        "val": [],
        "test": [],
    }
    for group_paths in groups.values():
        group_split = allocate(group_paths, rng)
        for split_name, paths in group_split.items():
            assignments[split_name].extend(paths)

    split_report: dict[str, dict[str, int]] = {}
    for split_name, paths in assignments.items():
        image_output = dataset_directory / "images" / split_name
        label_output = dataset_directory / "labels" / split_name
        image_output.mkdir(parents=True, exist_ok=True)
        label_output.mkdir(parents=True, exist_ok=True)
        counts = {"images": 0, "positive": 0, "negative": 0, "instances": 0}
        for image_path in sorted(paths):
            label_path = labels_all / f"{image_path.stem}.txt"
            shutil.copy2(image_path, image_output / image_path.name)
            shutil.copy2(label_path, label_output / label_path.name)
            lines = [
                line
                for line in label_path.read_text(encoding="utf-8").splitlines()
                if line.strip()
            ]
            counts["images"] += 1
            counts["instances"] += len(lines)
            counts["positive" if lines else "negative"] += 1
        split_report[split_name] = counts

    yaml_text = """# Single-session split: use for development, not final generalization claims.
path: .
train: images/train
val: images/val
test: images/test

names:
  0: mushroom
"""
    yaml_path = dataset_directory / "dataset.yaml"
    yaml_path.write_text(
        yaml_text, encoding="utf-8"
    )
    report = {
        "dataset_name": args.dataset_name,
        "seed": args.seed,
        "split_type": "stratified_random_within_single_session",
        "valid_for": "pipeline smoke test and first pilot training",
        "not_valid_for": "final deployment generalization claims",
        "splits": split_report,
    }
    report_path = dataset_directory / "reports" / "split_report.json"
    report_path.write_text(
        json.dumps(report, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    print(json.dumps(report, ensure_ascii=False, indent=2))
    print(f"Dataset YAML: {yaml_path}")


if __name__ == "__main__":
    main()
