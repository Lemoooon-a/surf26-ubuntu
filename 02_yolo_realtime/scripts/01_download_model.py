"""Download and verify the fixed YOLO26s-seg base model."""

import os
from pathlib import Path

from ultralytics import YOLO


STEP_DIRECTORY = Path(__file__).resolve().parents[1]
MODEL_DIRECTORY = STEP_DIRECTORY / "models"
MODEL_NAME = "yolo26s-seg.pt"
MODEL_PATH = MODEL_DIRECTORY / MODEL_NAME


def main() -> None:
    MODEL_DIRECTORY.mkdir(parents=True, exist_ok=True)

    if MODEL_PATH.exists():
        print("Model already exists:", MODEL_PATH)
    else:
        print("Downloading:", MODEL_NAME)
        previous_directory = Path.cwd()
        try:
            os.chdir(MODEL_DIRECTORY)
            YOLO(MODEL_NAME)
        finally:
            os.chdir(previous_directory)

    if not MODEL_PATH.exists():
        raise FileNotFoundError(f"Model download failed: {MODEL_PATH}")

    model = YOLO(str(MODEL_PATH))
    print("Model verified:", MODEL_PATH)
    print("Task:", model.task)


if __name__ == "__main__":
    main()

