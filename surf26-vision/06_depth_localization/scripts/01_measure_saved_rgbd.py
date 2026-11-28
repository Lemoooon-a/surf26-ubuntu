"""Run YOLO segmentation and 3D geometry measurement on saved RGB-D pairs."""

from __future__ import annotations

import argparse
from datetime import datetime
import json
from pathlib import Path
import sys
from typing import Any

import cv2
import numpy as np
import torch
from ultralytics import YOLO

from geometry_measurement import (
    Intrinsics,
    binary_mask_from_yolo,
    colorize_depth,
    measure_instance,
)


STEP_DIRECTORY = Path(__file__).resolve().parents[1]
PROJECT_DIRECTORY = STEP_DIRECTORY.parent
DEFAULT_CONFIG_PATH = STEP_DIRECTORY / "config" / "geometry_config.json"
DEFAULT_SESSIONS_DIRECTORY = (
    PROJECT_DIRECTORY / "03_dataset_collection" / "data" / "sessions"
)
DEFAULT_WEIGHTS_PATH = (
    PROJECT_DIRECTORY
    / "05_model_training"
    / "runs"
    / "mushroom_formal_v2_20260809"
    / "weights"
    / "best.pt"
)
DEFAULT_OUTPUT_DIRECTORY = STEP_DIRECTORY / "outputs"


def parse_arguments() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description=(
            "Measure surface distance, XYZ, plane normal and longest planar "
            "diameter from saved aligned RGB-D data."
        )
    )
    parser.add_argument("session", help="Capture session name")
    parser.add_argument(
        "--stem",
        help="One capture stem; omit to process the complete session",
    )
    parser.add_argument("--weights", type=Path, default=DEFAULT_WEIGHTS_PATH)
    parser.add_argument("--config", type=Path, default=DEFAULT_CONFIG_PATH)
    parser.add_argument(
        "--sessions-dir",
        type=Path,
        default=DEFAULT_SESSIONS_DIRECTORY,
    )
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=DEFAULT_OUTPUT_DIRECTORY,
    )
    parser.add_argument("--imgsz", type=int, default=640)
    parser.add_argument("--conf", type=float, default=0.5)
    parser.add_argument(
        "--device",
        default="auto",
        help="'auto', 'cpu' or a CUDA device such as '0'",
    )
    parser.add_argument(
        "--max-images",
        type=int,
        default=0,
        help="Maximum images to process; 0 means all",
    )
    return parser.parse_args()


def resolve_device(value: str) -> str | int:
    if value != "auto":
        return int(value) if value.isdigit() else value
    return 0 if torch.cuda.is_available() else "cpu"


def json_ready(value: Any) -> Any:
    if isinstance(value, np.generic):
        return value.item()
    if isinstance(value, np.ndarray):
        return value.tolist()
    raise TypeError(f"Cannot serialize {type(value).__name__}")


def draw_instance(
    image: np.ndarray,
    instance: dict[str, Any],
    helpers: dict[str, Any],
    color: tuple[int, int, int],
) -> None:
    mask = helpers["mask"]
    overlay = image.copy()
    overlay[mask > 0] = color
    cv2.addWeighted(overlay, 0.28, image, 0.72, 0, dst=image)
    contours, _ = cv2.findContours(
        mask,
        cv2.RETR_EXTERNAL,
        cv2.CHAIN_APPROX_SIMPLE,
    )
    cv2.drawContours(image, contours, -1, color, 2, cv2.LINE_AA)

    if "center_pixel" not in helpers:
        return
    center = tuple(int(value) for value in helpers["center_pixel"])
    endpoints = helpers["diameter_pixels"]
    first = tuple(int(value) for value in endpoints[0])
    second = tuple(int(value) for value in endpoints[1])
    cv2.line(image, first, second, (255, 255, 0), 3, cv2.LINE_AA)
    cv2.circle(image, center, 7, (0, 0, 255), -1, cv2.LINE_AA)
    cv2.circle(image, center, 11, (255, 255, 255), 2, cv2.LINE_AA)

    surface = instance["measurement"]["surface"]
    diameter_mm = instance["measurement"]["diameter"]["diameter_m"] * 1000
    label = (
        f"#{instance['instance_id']} {instance['class_name']} "
        f"{instance['confidence']:.2f} | "
        f"Z {surface['center_z_m']:.3f} m | D {diameter_mm:.1f} mm"
    )
    text_x = max(5, min(center[0] + 12, image.shape[1] - 520))
    text_y = max(28, center[1] - 12)
    cv2.putText(
        image,
        label,
        (text_x, text_y),
        cv2.FONT_HERSHEY_SIMPLEX,
        0.65,
        (0, 0, 0),
        4,
        cv2.LINE_AA,
    )
    cv2.putText(
        image,
        label,
        (text_x, text_y),
        cv2.FONT_HERSHEY_SIMPLEX,
        0.65,
        (255, 255, 255),
        2,
        cv2.LINE_AA,
    )


def load_capture(
    session_directory: Path,
    metadata_path: Path,
) -> tuple[np.ndarray, np.ndarray, dict[str, Any], Path, Path]:
    metadata = json.loads(metadata_path.read_text(encoding="utf-8"))
    files = metadata["files"]
    rgb_path = session_directory / files["rgb"]
    depth_path = session_directory / files["depth"]
    color = cv2.imread(str(rgb_path), cv2.IMREAD_COLOR)
    depth = cv2.imread(str(depth_path), cv2.IMREAD_UNCHANGED)
    if color is None:
        raise ValueError(f"Could not read RGB image: {rgb_path}")
    if depth is None:
        raise ValueError(f"Could not read depth image: {depth_path}")
    # Some OpenCV builds expose a single-channel PNG as HxWx1 instead of HxW.
    if depth.ndim == 3 and depth.shape[2] == 1:
        depth = depth[:, :, 0]
    if depth.dtype != np.uint16:
        raise ValueError(f"Depth must be uint16, got {depth.dtype}: {depth_path}")
    if color.shape[:2] != depth.shape[:2]:
        raise ValueError(
            f"RGB and aligned depth sizes differ: {color.shape[:2]} vs "
            f"{depth.shape[:2]}"
        )
    return color, depth, metadata, rgb_path, depth_path


def process_capture(
    model: YOLO,
    color: np.ndarray,
    depth: np.ndarray,
    metadata: dict[str, Any],
    geometry_config: dict[str, Any],
    imgsz: int,
    conf: float,
    device: str | int,
) -> tuple[dict[str, Any], np.ndarray, np.ndarray]:
    intrinsics_dict = metadata["streams"]["aligned_depth"]["intrinsics"]
    intrinsics = Intrinsics.from_dict(intrinsics_dict)
    expected_shape = (intrinsics.height, intrinsics.width)
    actual_shape = tuple(int(value) for value in depth.shape[:2])
    if depth.ndim != 2 or expected_shape != actual_shape:
        raise ValueError(
            "Metadata intrinsics dimensions do not match the aligned depth: "
            f"expected {expected_shape}, got {depth.shape}"
        )
    depth_scale = float(metadata["device"]["depth_scale_meters_per_unit"])

    result = model.predict(
        source=color,
        imgsz=imgsz,
        conf=conf,
        device=device,
        verbose=False,
    )[0]
    annotated = color.copy()
    instances: list[dict[str, Any]] = []
    palette = [
        (0, 200, 255),
        (255, 150, 0),
        (80, 220, 80),
        (220, 80, 220),
        (255, 80, 80),
    ]

    if result.boxes is not None and result.masks is not None:
        masks = result.masks.data.detach().cpu().numpy()
        boxes = result.boxes
        classes = boxes.cls.detach().cpu().numpy().astype(int)
        confidences = boxes.conf.detach().cpu().numpy()
        xyxy_values = boxes.xyxy.detach().cpu().numpy()
        for index, mask_data in enumerate(masks):
            mask = binary_mask_from_yolo(mask_data, depth.shape)
            measurement, helpers = measure_instance(
                mask=mask,
                depth_raw=depth,
                depth_scale=depth_scale,
                intrinsics=intrinsics,
                config=geometry_config,
            )
            class_id = int(classes[index])
            class_name = str(model.names[class_id])
            instance = {
                "instance_id": index + 1,
                "class_id": class_id,
                "class_name": class_name,
                "confidence": float(confidences[index]),
                "bounding_box_xyxy": [
                    float(value) for value in xyxy_values[index]
                ],
                "measurement": measurement,
            }
            instances.append(instance)
            draw_instance(
                annotated,
                instance,
                helpers,
                palette[index % len(palette)],
            )

    cv2.putText(
        annotated,
        f"Instances: {len(instances)} | distances and diameter are in 3D",
        (18, 34),
        cv2.FONT_HERSHEY_SIMPLEX,
        0.8,
        (0, 0, 0),
        4,
        cv2.LINE_AA,
    )
    cv2.putText(
        annotated,
        f"Instances: {len(instances)} | distances and diameter are in 3D",
        (18, 34),
        cv2.FONT_HERSHEY_SIMPLEX,
        0.8,
        (0, 255, 0),
        2,
        cv2.LINE_AA,
    )

    depth_config = geometry_config["depth"]
    depth_visual = colorize_depth(
        depth_raw=depth,
        depth_scale=depth_scale,
        minimum_m=float(depth_config["minimum_m"]),
        maximum_m=float(depth_config["maximum_m"]),
    )
    report = {
        "schema_version": 1,
        "stem": metadata["stem"],
        "session": metadata["session"],
        "source_capture_time": metadata["captured_at"],
        "coordinate_system": (
            "RealSense optical camera coordinates: +X right, +Y down, +Z forward"
        ),
        "depth_scale_meters_per_unit": depth_scale,
        "intrinsics": intrinsics_dict,
        "model": {
            "task": model.task,
            "imgsz": imgsz,
            "confidence_threshold": conf,
            "device": str(device),
        },
        "instance_count": len(instances),
        "instances": instances,
    }
    return report, annotated, depth_visual


def main() -> None:
    args = parse_arguments()
    if not 0 <= args.conf <= 1:
        raise ValueError("--conf must be between 0 and 1")
    if args.max_images < 0:
        raise ValueError("--max-images must be zero or positive")

    config_path = args.config.resolve()
    weights_path = args.weights.resolve()
    session_directory = args.sessions_dir.resolve() / args.session
    if not config_path.exists():
        raise FileNotFoundError(f"Geometry config not found: {config_path}")
    if not weights_path.exists():
        raise FileNotFoundError(f"Model weights not found: {weights_path}")
    if not session_directory.is_dir():
        raise FileNotFoundError(f"Session not found: {session_directory}")

    geometry_config = json.loads(config_path.read_text(encoding="utf-8"))
    metadata_directory = session_directory / "metadata"
    if args.stem:
        metadata_paths = [metadata_directory / f"{args.stem}.json"]
    else:
        metadata_paths = sorted(metadata_directory.glob("*.json"))
    metadata_paths = [path for path in metadata_paths if path.exists()]
    if args.max_images:
        metadata_paths = metadata_paths[: args.max_images]
    if not metadata_paths:
        raise FileNotFoundError("No matching capture metadata found")

    device = resolve_device(args.device)
    print("Loading model:", weights_path)
    print("Device:", device)
    model = YOLO(str(weights_path))
    if model.task != "segment":
        raise ValueError(f"Expected a segmentation model, got {model.task}")

    run_name = datetime.now().strftime("%Y%m%d_%H%M%S")
    output_root = args.output_dir.resolve() / f"{args.session}_{run_name}"
    reports_directory = output_root / "measurements"
    visuals_directory = output_root / "visualizations"
    reports_directory.mkdir(parents=True, exist_ok=False)
    visuals_directory.mkdir(parents=True, exist_ok=False)

    summary_rows: list[dict[str, Any]] = []
    for number, metadata_path in enumerate(metadata_paths, start=1):
        color, depth, metadata, rgb_path, depth_path = load_capture(
            session_directory,
            metadata_path,
        )
        report, annotated, depth_visual = process_capture(
            model=model,
            color=color,
            depth=depth,
            metadata=metadata,
            geometry_config=geometry_config,
            imgsz=args.imgsz,
            conf=args.conf,
            device=device,
        )
        report["source_files"] = {
            "rgb": str(rgb_path),
            "depth": str(depth_path),
            "metadata": str(metadata_path),
        }
        report["weights"] = str(weights_path)
        report_path = reports_directory / f"{metadata['stem']}.json"
        report_path.write_text(
            json.dumps(
                report,
                ensure_ascii=False,
                indent=2,
                default=json_ready,
            ),
            encoding="utf-8",
        )

        combined = np.hstack((annotated, depth_visual))
        visual_path = visuals_directory / f"{metadata['stem']}.jpg"
        if not cv2.imwrite(str(visual_path), combined):
            raise RuntimeError(f"Could not save visualization: {visual_path}")

        statuses = [
            instance["measurement"]["status"]
            for instance in report["instances"]
        ]
        summary_rows.append(
            {
                "stem": metadata["stem"],
                "instance_count": report["instance_count"],
                "statuses": statuses,
            }
        )
        print(
            f"[{number}/{len(metadata_paths)}] {metadata['stem']}: "
            f"{report['instance_count']} instance(s), {statuses}"
        )

    summary = {
        "schema_version": 1,
        "session": args.session,
        "created_at": datetime.now().astimezone().isoformat(timespec="seconds"),
        "weights": str(weights_path),
        "geometry_config": geometry_config,
        "captures_processed": len(summary_rows),
        "captures": summary_rows,
        "output_directory": str(output_root),
    }
    (output_root / "summary.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    print("Finished.")
    print("Results:", output_root)


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("\nStopped by user.")
        sys.exit(130)
