"""Evaluate trained segmentation weights on the selected test split."""

from __future__ import annotations

import argparse
from datetime import datetime
from pathlib import Path

from ultralytics import YOLO

from training_common import (
    DEFAULT_DATASET_NAME,
    RUNS_DIRECTORY,
    create_runtime_data_yaml,
)


def parse_arguments() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Evaluate a trained model.")
    parser.add_argument("weights", type=Path)
    parser.add_argument("--device", default="cpu")
    parser.add_argument("--imgsz", type=int, default=640)
    parser.add_argument("--name", default="")
    parser.add_argument("--dataset-name", default=DEFAULT_DATASET_NAME)
    parser.add_argument(
        "--plots",
        action="store_true",
        help="Generate evaluation plots; disabled by default.",
    )
    return parser.parse_args()


def main() -> None:
    args = parse_arguments()
    if not args.weights.exists():
        raise FileNotFoundError(args.weights)
    data_yaml = create_runtime_data_yaml(args.dataset_name)
    run_name = args.name or (
        "test_" + datetime.now().strftime("%Y%m%d_%H%M%S")
    )
    model = YOLO(str(args.weights))
    metrics = model.val(
        data=str(data_yaml),
        split="test",
        imgsz=args.imgsz,
        batch=1,
        device=args.device,
        workers=0 if args.device == "cpu" else 4,
        plots=args.plots,
        project=str(RUNS_DIRECTORY),
        name=run_name,
    )
    print(f"Box mAP50-95: {metrics.box.map:.4f}")
    print(f"Mask mAP50-95: {metrics.seg.map:.4f}")
    print(f"Mask mAP50: {metrics.seg.map50:.4f}")
    print(
        "Warning: this test split comes from the same capture session as "
        "training, so these metrics do not measure real deployment "
        "generalization."
    )


if __name__ == "__main__":
    main()
