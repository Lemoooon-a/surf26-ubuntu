"""Short CPU training that verifies the full segmentation training pipeline."""

from __future__ import annotations

import argparse
from datetime import datetime

from ultralytics import YOLO

from training_common import (
    DEFAULT_MODEL_PATH,
    DEFAULT_DATASET_NAME,
    RUNS_DIRECTORY,
    create_runtime_data_yaml,
    load_augmentation,
)


def parse_arguments() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Run a short CPU smoke train.")
    parser.add_argument("--epochs", type=int, default=3)
    parser.add_argument("--imgsz", type=int, default=640)
    parser.add_argument("--batch", type=int, default=2)
    parser.add_argument("--name", default="")
    parser.add_argument("--dataset-name", default=DEFAULT_DATASET_NAME)
    return parser.parse_args()


def main() -> None:
    args = parse_arguments()
    if args.epochs < 1:
        raise ValueError("epochs must be at least 1")
    data_yaml = create_runtime_data_yaml(args.dataset_name)
    augmentation = load_augmentation()
    run_name = args.name or (
        "smoke_cpu_" + datetime.now().strftime("%Y%m%d_%H%M%S")
    )

    print("This is a pipeline smoke test, not the final model.")
    print(f"Run name: {run_name}")
    model = YOLO(str(DEFAULT_MODEL_PATH))
    model.train(
        data=str(data_yaml),
        epochs=args.epochs,
        imgsz=args.imgsz,
        batch=args.batch,
        device="cpu",
        workers=0,
        cache=False,
        pretrained=True,
        optimizer="auto",
        patience=max(5, args.epochs),
        seed=26,
        deterministic=True,
        amp=False,
        plots=True,
        close_mosaic=max(1, min(10, args.epochs // 3)),
        project=str(RUNS_DIRECTORY),
        name=run_name,
        exist_ok=False,
        **augmentation,
    )

    best_path = RUNS_DIRECTORY / run_name / "weights" / "best.pt"
    print("\nSmoke training completed.")
    print(f"Best weights: {best_path}")
    print("Do not treat smoke-run metrics as final accuracy.")


if __name__ == "__main__":
    main()
