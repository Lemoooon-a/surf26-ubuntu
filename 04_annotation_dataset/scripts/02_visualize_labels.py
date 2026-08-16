"""Render YOLO segmentation labels over RGB images for visual QA."""

from __future__ import annotations

import argparse
import math
from pathlib import Path
import random

import cv2
import numpy as np


STEP_DIRECTORY = Path(__file__).resolve().parents[1]


def parse_arguments() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Visualize segmentation labels.")
    parser.add_argument(
        "--dataset-name", default="mushroom_pilot_v1"
    )
    parser.add_argument("--count", type=int, default=20)
    parser.add_argument("--seed", type=int, default=26)
    return parser.parse_args()


def read_polygons(label_path: Path, width: int, height: int) -> list[np.ndarray]:
    polygons: list[np.ndarray] = []
    for line in label_path.read_text(encoding="utf-8").splitlines():
        tokens = line.strip().split()
        if not tokens:
            continue
        coordinates = np.asarray(
            [float(value) for value in tokens[1:]], dtype=np.float32
        ).reshape(-1, 2)
        coordinates[:, 0] *= width
        coordinates[:, 1] *= height
        polygons.append(np.rint(coordinates).astype(np.int32))
    return polygons


def render_one(image_path: Path, label_path: Path) -> np.ndarray:
    image = cv2.imread(str(image_path), cv2.IMREAD_COLOR)
    if image is None:
        raise RuntimeError(f"Could not read {image_path}")
    overlay = image.copy()
    polygons = read_polygons(label_path, image.shape[1], image.shape[0])
    for index, polygon in enumerate(polygons, start=1):
        color = (0, 180, 255)
        cv2.fillPoly(overlay, [polygon], color)
        cv2.polylines(image, [polygon], True, (0, 80, 255), 2, cv2.LINE_AA)
        moments = cv2.moments(polygon)
        if moments["m00"]:
            center = (
                int(moments["m10"] / moments["m00"]),
                int(moments["m01"] / moments["m00"]),
            )
            cv2.putText(
                image,
                str(index),
                center,
                cv2.FONT_HERSHEY_SIMPLEX,
                0.6,
                (255, 0, 0),
                2,
                cv2.LINE_AA,
            )
    blended = cv2.addWeighted(overlay, 0.35, image, 0.65, 0)
    cv2.putText(
        blended,
        f"{image_path.name} | instances={len(polygons)}",
        (12, 28),
        cv2.FONT_HERSHEY_SIMPLEX,
        0.65,
        (0, 255, 0),
        2,
        cv2.LINE_AA,
    )
    return blended


def main() -> None:
    args = parse_arguments()
    dataset_directory = STEP_DIRECTORY / "datasets" / args.dataset_name
    images_directory = dataset_directory / "images" / "all"
    labels_directory = dataset_directory / "labels" / "all"
    output_directory = dataset_directory / "reports" / "label_previews"
    output_directory.mkdir(parents=True, exist_ok=True)

    image_paths = sorted(images_directory.glob("*.jpg"))
    if not image_paths:
        raise FileNotFoundError(f"No images in {images_directory}")

    rng = random.Random(args.seed)
    selected = rng.sample(image_paths, min(args.count, len(image_paths)))
    rendered: list[np.ndarray] = []
    for image_path in selected:
        label_path = labels_directory / f"{image_path.stem}.txt"
        preview = render_one(image_path, label_path)
        cv2.imwrite(str(output_directory / image_path.name), preview)
        rendered.append(
            cv2.resize(preview, (384, 216), interpolation=cv2.INTER_AREA)
        )

    columns = 4
    rows = math.ceil(len(rendered) / columns)
    blank = np.zeros_like(rendered[0])
    while len(rendered) < rows * columns:
        rendered.append(blank.copy())
    contact_rows = [
        np.hstack(rendered[row * columns : (row + 1) * columns])
        for row in range(rows)
    ]
    contact_sheet = np.vstack(contact_rows)
    contact_path = dataset_directory / "reports" / "label_contact_sheet.jpg"
    cv2.imwrite(str(contact_path), contact_sheet)
    print(f"Rendered previews: {len(selected)}")
    print(f"Contact sheet: {contact_path}")


if __name__ == "__main__":
    main()
