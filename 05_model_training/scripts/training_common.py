"""Shared paths and settings for SURF_26 training scripts."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any


STEP_DIRECTORY = Path(__file__).resolve().parents[1]
PROJECT_DIRECTORY = STEP_DIRECTORY.parent
DATASETS_DIRECTORY = PROJECT_DIRECTORY / "04_annotation_dataset" / "datasets"
DEFAULT_DATASET_NAME = "mushroom_formal_v2"
AUGMENTATION_PATH = STEP_DIRECTORY / "config" / "pilot_augmentation.json"
DEFAULT_MODEL_PATH = (
    PROJECT_DIRECTORY
    / "02_yolo_realtime"
    / "models"
    / "yolo26s-seg.pt"
)
RUNS_DIRECTORY = STEP_DIRECTORY / "runs"


def dataset_directory(dataset_name: str = DEFAULT_DATASET_NAME) -> Path:
    return DATASETS_DIRECTORY / dataset_name


def create_runtime_data_yaml(
    dataset_name: str = DEFAULT_DATASET_NAME,
) -> Path:
    """Write a local absolute-path YAML so Ultralytics resolves data reliably."""
    dataset_path = dataset_directory(dataset_name).resolve().as_posix()
    runtime_data_yaml = (
        STEP_DIRECTORY / "config" / f"runtime_{dataset_name}.yaml"
    )
    content = f"""# Generated locally; regenerate after moving the project.
path: {dataset_path}
train: images/train
val: images/val
test: images/test

names:
  0: mushroom
"""
    runtime_data_yaml.parent.mkdir(parents=True, exist_ok=True)
    runtime_data_yaml.write_text(content, encoding="utf-8")
    return runtime_data_yaml


def load_augmentation() -> dict[str, Any]:
    return json.loads(AUGMENTATION_PATH.read_text(encoding="utf-8"))


def count_dataset(
    dataset_name: str = DEFAULT_DATASET_NAME,
) -> dict[str, dict[str, int]]:
    source_directory = dataset_directory(dataset_name)
    result: dict[str, dict[str, int]] = {}
    for split in ("train", "val", "test"):
        image_directory = source_directory / "images" / split
        label_directory = source_directory / "labels" / split
        images = sorted(image_directory.glob("*.jpg"))
        labels = sorted(label_directory.glob("*.txt"))
        positive = sum(path.stat().st_size > 0 for path in labels)
        instances = sum(
            sum(1 for line in path.read_text(encoding="utf-8").splitlines() if line.strip())
            for path in labels
        )
        result[split] = {
            "images": len(images),
            "labels": len(labels),
            "positive": positive,
            "negative": len(labels) - positive,
            "instances": instances,
        }
    return result
