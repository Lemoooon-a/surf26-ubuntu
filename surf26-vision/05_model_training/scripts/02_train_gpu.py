"""Formal YOLO26s-seg training on an NVIDIA GPU."""

from __future__ import annotations

import argparse
from datetime import datetime
from pathlib import Path

from ultralytics import YOLO

from training_common import (
    DEFAULT_MODEL_PATH,
    DEFAULT_DATASET_NAME,
    RUNS_DIRECTORY,
    create_runtime_data_yaml,
    load_augmentation,
)


def parse_arguments() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Train on an NVIDIA GPU.")
    parser.add_argument(
        "--model",
        default=str(DEFAULT_MODEL_PATH),
        help="Pretrained yolo26s-seg.pt path or model name",
    )
    parser.add_argument("--epochs", type=int, default=150)
    parser.add_argument("--imgsz", type=int, default=640)
    parser.add_argument(
        "--batch",
        type=parse_batch,
        default=0.60,
        help="Integer batch size or GPU-memory fraction such as 0.60",
    )
    parser.add_argument("--device", default="0")
    parser.add_argument("--workers", type=int, default=4)
    parser.add_argument("--name", default="")
    parser.add_argument("--dataset-name", default=DEFAULT_DATASET_NAME)
    parser.add_argument(
        "--plots",
        action="store_true",
        help=(
            "Generate Ultralytics plots. Disabled by default because this "
            "environment has conflicting Intel OpenMP runtimes."
        ),
    )
    return parser.parse_args()


def parse_batch(value: str) -> int | float:
    """Keep fixed batch sizes as int; fractions remain float for Ultralytics."""
    parsed = float(value)
    if parsed >= 1.0 and parsed.is_integer():
        return int(parsed)
    return parsed


def main() -> None:
    args = parse_arguments()
    data_yaml = create_runtime_data_yaml(args.dataset_name)
    augmentation = load_augmentation()
    run_name = args.name or (
        f"formal_gpu_{args.dataset_name}_"
        + datetime.now().strftime("%Y%m%d_%H%M%S")
    )
    model_source = Path(args.model)
    model_value = str(model_source.resolve()) if model_source.exists() else args.model

    model = YOLO(model_value)
    model.train(
        data=str(data_yaml),
        epochs=args.epochs,
        imgsz=args.imgsz,
        batch=args.batch,
        device=args.device,
        workers=args.workers,
        cache=False,
        pretrained=True,
        optimizer="auto",
        patience=30,
        seed=26,
        deterministic=True,
        amp=True,
        plots=args.plots,
        save_period=10,
        close_mosaic=min(10, max(1, args.epochs // 10)),
        project=str(RUNS_DIRECTORY),
        name=run_name,
        exist_ok=False,
        **augmentation,
    )

    print(f"Best weights: {RUNS_DIRECTORY / run_name / 'weights' / 'best.pt'}")


if __name__ == "__main__":
    main()
