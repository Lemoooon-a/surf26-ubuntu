"""Check the model, dataset, packages, and compute device before training."""

from __future__ import annotations

import argparse
import json
import sys

import torch
import ultralytics
from ultralytics import YOLO
from ultralytics.data.utils import check_det_dataset

from training_common import (
    DEFAULT_MODEL_PATH,
    DEFAULT_DATASET_NAME,
    create_runtime_data_yaml,
    count_dataset,
    load_augmentation,
)


def parse_arguments() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Check training readiness.")
    parser.add_argument("--dataset-name", default=DEFAULT_DATASET_NAME)
    return parser.parse_args()


def main() -> None:
    args = parse_arguments()
    data_yaml = create_runtime_data_yaml(args.dataset_name)
    if not DEFAULT_MODEL_PATH.exists():
        raise FileNotFoundError(DEFAULT_MODEL_PATH)

    counts = count_dataset(args.dataset_name)
    errors: list[str] = []
    for split in ("train", "val", "test"):
        actual = counts[split]
        if actual["images"] == 0:
            errors.append(f"{split}: no images")
        if actual["images"] != actual["labels"]:
            errors.append(f"{split}: image/label counts differ")
        if actual["positive"] == 0:
            errors.append(f"{split}: no positive images")
        if actual["negative"] == 0:
            errors.append(f"{split}: no negative images")

    dataset_info = check_det_dataset(str(data_yaml))
    model = YOLO(str(DEFAULT_MODEL_PATH))
    if model.task != "segment":
        errors.append(f"Expected segment model, got task={model.task}")

    print("===== Training readiness =====")
    print(f"Dataset: {args.dataset_name}")
    print(f"Python: {sys.executable}")
    print(f"Ultralytics: {ultralytics.__version__}")
    print(f"PyTorch: {torch.__version__}")
    print(f"CUDA available: {torch.cuda.is_available()}")
    if torch.cuda.is_available():
        print(f"GPU: {torch.cuda.get_device_name(0)}")
    else:
        print("Device: CPU (use only for smoke training)")
    print(f"Model: {DEFAULT_MODEL_PATH}")
    print(f"Model task: {model.task}")
    print(f"Dataset YAML: {data_yaml}")
    print(f"Dataset classes: {dataset_info['names']}")
    print("Dataset counts:")
    print(json.dumps(counts, ensure_ascii=False, indent=2))
    print("Augmentation:")
    print(json.dumps(load_augmentation(), ensure_ascii=False, indent=2))

    if errors:
        print("\nFAILED")
        for error in errors:
            print(f"  - {error}")
        raise SystemExit(1)
    print("\nPASSED: model and selected dataset are ready for training.")


if __name__ == "__main__":
    main()
