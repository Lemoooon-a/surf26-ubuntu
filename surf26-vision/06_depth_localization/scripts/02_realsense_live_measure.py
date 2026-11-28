"""Real-time RealSense segmentation, surface XYZ and planar diameter.

The displayed instance number is only a per-frame index. It is not a stable
tracking ID. Geometry is reported in the RealSense optical camera coordinate
system: +X right, +Y down and +Z forward.
"""

from __future__ import annotations

import argparse
from datetime import datetime
import json
from pathlib import Path
import sys
import time
from typing import Any, TextIO

import cv2
import numpy as np
import pyrealsense2 as rs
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
DEFAULT_WEIGHTS_PATH = (
    PROJECT_DIRECTORY
    / "05_model_training"
    / "runs"
    / "mushroom_formal_v2_20260809"
    / "weights"
    / "best.pt"
)
DISPLAY_WIDTH = 640
DISPLAY_HEIGHT = 360


def parse_arguments() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description=(
            "Run real-time YOLO instance segmentation and RGB-D geometry "
            "measurement with a RealSense camera."
        )
    )
    parser.add_argument("--weights", type=Path, default=DEFAULT_WEIGHTS_PATH)
    parser.add_argument("--config", type=Path, default=DEFAULT_CONFIG_PATH)
    parser.add_argument("--imgsz", type=int, default=640)
    parser.add_argument("--conf", type=float, default=0.5)
    parser.add_argument(
        "--device",
        default="auto",
        help="'auto', 'cpu' or a CUDA device such as '0'",
    )
    parser.add_argument(
        "--serial",
        default="941322072692",
        help="RealSense serial number; use an empty string for any device",
    )
    parser.add_argument(
        "--print-every",
        type=int,
        default=5,
        help="Print structured measurements every N processed frames",
    )
    parser.add_argument(
        "--jsonl",
        type=Path,
        help="Optional JSON Lines file for frame-by-frame measurements",
    )
    parser.add_argument(
        "--max-frames",
        type=int,
        default=0,
        help="Stop after N processed frames; 0 means run until Q/Esc",
    )
    parser.add_argument(
        "--no-display",
        action="store_true",
        help="Do not open an OpenCV window; useful for automated checks",
    )
    return parser.parse_args()


def resolve_device(value: str) -> str | int:
    if value != "auto":
        return int(value) if value.isdigit() else value
    return 0 if torch.cuda.is_available() else "cpu"


def intrinsics_from_realsense(value: rs.intrinsics) -> Intrinsics:
    return Intrinsics(
        width=int(value.width),
        height=int(value.height),
        fx=float(value.fx),
        fy=float(value.fy),
        ppx=float(value.ppx),
        ppy=float(value.ppy),
    )


def draw_instance(
    image: np.ndarray,
    instance: dict[str, Any],
    helpers: dict[str, Any],
    color: tuple[int, int, int],
) -> None:
    mask = helpers["mask"]
    overlay = image.copy()
    overlay[mask > 0] = color
    cv2.addWeighted(overlay, 0.25, image, 0.75, 0, dst=image)
    contours, _ = cv2.findContours(
        mask,
        cv2.RETR_EXTERNAL,
        cv2.CHAIN_APPROX_SIMPLE,
    )
    cv2.drawContours(image, contours, -1, color, 2, cv2.LINE_AA)

    measurement = instance["measurement"]
    status = measurement["status"]
    box = instance["bounding_box_xyxy"]
    anchor_x = max(8, int(box[0]))
    anchor_y = max(55, int(box[1]) - 12)

    if "center_pixel" in helpers and status == "OK":
        center = tuple(int(value) for value in helpers["center_pixel"])
        endpoints = helpers["diameter_pixels"]
        first = tuple(int(value) for value in endpoints[0])
        second = tuple(int(value) for value in endpoints[1])
        cv2.line(image, first, second, (255, 255, 0), 3, cv2.LINE_AA)
        cv2.circle(image, center, 7, (0, 0, 255), -1, cv2.LINE_AA)
        cv2.circle(image, center, 11, (255, 255, 255), 2, cv2.LINE_AA)

        surface = measurement["surface"]
        xyz = surface["center_xyz_m"]
        diameter_mm = measurement["diameter"]["diameter_m"] * 1000.0
        first_line = (
            f"#{instance['instance_id']} {instance['class_name']} "
            f"conf {instance['confidence']:.2f}"
        )
        second_line = (
            f"XYZ [{xyz[0]:+.3f}, {xyz[1]:+.3f}, {xyz[2]:.3f}] m | "
            f"depth {surface['center_z_m']:.3f} m | D {diameter_mm:.1f} mm"
        )
    else:
        first_line = (
            f"#{instance['instance_id']} {instance['class_name']} "
            f"conf {instance['confidence']:.2f} | INVALID"
        )
        second_line = ""

    lines = (first_line, second_line)
    text_color = (255, 255, 255) if status == "OK" else (0, 255, 255)
    for line_index, line in enumerate(lines):
        position = (anchor_x, anchor_y + line_index * 27)
        cv2.putText(
            image,
            line,
            position,
            cv2.FONT_HERSHEY_SIMPLEX,
            0.62,
            (0, 0, 0),
            4,
            cv2.LINE_AA,
        )
        cv2.putText(
            image,
            line,
            position,
            cv2.FONT_HERSHEY_SIMPLEX,
            0.62,
            text_color,
            2,
            cv2.LINE_AA,
        )


def make_frame_report(
    model: YOLO,
    color_image: np.ndarray,
    depth_image: np.ndarray,
    depth_scale: float,
    intrinsics: Intrinsics,
    geometry_config: dict[str, Any],
    imgsz: int,
    conf: float,
    device: str | int,
    frame_number: int,
) -> tuple[dict[str, Any], np.ndarray]:
    result = model.predict(
        source=color_image,
        imgsz=imgsz,
        conf=conf,
        device=device,
        verbose=False,
    )[0]
    annotated = color_image.copy()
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
        classes = result.boxes.cls.detach().cpu().numpy().astype(int)
        confidences = result.boxes.conf.detach().cpu().numpy()
        boxes = result.boxes.xyxy.detach().cpu().numpy()
        for index, mask_data in enumerate(masks):
            mask = binary_mask_from_yolo(mask_data, depth_image.shape)
            measurement, helpers = measure_instance(
                mask=mask,
                depth_raw=depth_image,
                depth_scale=depth_scale,
                intrinsics=intrinsics,
                config=geometry_config,
            )
            class_id = int(classes[index])
            instance = {
                "instance_id": index + 1,
                "class_id": class_id,
                "class_name": str(model.names[class_id]),
                "confidence": float(confidences[index]),
                "bounding_box_xyxy": [float(value) for value in boxes[index]],
                "measurement": measurement,
            }
            instances.append(instance)
            draw_instance(
                annotated,
                instance,
                helpers,
                palette[index % len(palette)],
            )

    report = {
        "schema_version": 1,
        "timestamp": datetime.now().astimezone().isoformat(timespec="milliseconds"),
        "frame_number": frame_number,
        "coordinate_system": (
            "RealSense optical camera coordinates: +X right, +Y down, +Z forward"
        ),
        "instance_count": len(instances),
        "instances": instances,
        "model_inference_ms": float(result.speed.get("inference", 0.0)),
    }
    return report, annotated


def concise_console_report(report: dict[str, Any], loop_fps: float) -> str:
    del loop_fps
    entries: list[str] = []
    for instance in report["instances"]:
        measurement = instance["measurement"]
        if measurement["status"] == "OK" and "surface" in measurement:
            xyz = measurement["surface"]["center_xyz_m"]
            diameter_mm = measurement["diameter"]["diameter_m"] * 1000.0
            entries.append(
                f"#{instance['instance_id']} "
                f"conf={instance['confidence']:.2f} "
                f"XYZ=({xyz[0]:+.3f},{xyz[1]:+.3f},{xyz[2]:.3f})m "
                f"depth={measurement['surface']['center_z_m']:.3f}m "
                f"D={diameter_mm:.1f}mm "
            )
        else:
            entries.append(
                f"#{instance['instance_id']} "
                f"conf={instance['confidence']:.2f} INVALID"
            )
    return " | ".join(entries) if entries else "no instances"


def open_jsonl(path: Path | None) -> TextIO | None:
    if path is None:
        return None
    resolved = path.resolve()
    resolved.parent.mkdir(parents=True, exist_ok=True)
    print("JSONL output:", resolved)
    return resolved.open("a", encoding="utf-8")


def main() -> None:
    args = parse_arguments()
    if not 0.0 <= args.conf <= 1.0:
        raise ValueError("--conf must be between 0 and 1")
    if args.print_every <= 0:
        raise ValueError("--print-every must be positive")
    if args.max_frames < 0:
        raise ValueError("--max-frames must be zero or positive")

    weights_path = args.weights.resolve()
    config_path = args.config.resolve()
    if not weights_path.exists():
        raise FileNotFoundError(f"Model not found: {weights_path}")
    if not config_path.exists():
        raise FileNotFoundError(f"Geometry config not found: {config_path}")
    geometry_config = json.loads(config_path.read_text(encoding="utf-8"))

    device = resolve_device(args.device)
    print("Loading model:", weights_path)
    print("Compute device:", device)
    model = YOLO(str(weights_path))
    if model.task != "segment":
        raise ValueError(f"Expected segmentation weights, got {model.task}")

    pipeline = rs.pipeline()
    camera_config = rs.config()
    if args.serial:
        camera_config.enable_device(args.serial)
    camera_config.enable_stream(
        rs.stream.depth,
        848,
        480,
        rs.format.z16,
        30,
    )
    camera_config.enable_stream(
        rs.stream.color,
        1280,
        720,
        rs.format.bgr8,
        30,
    )

    print("Starting RealSense...")
    profile = pipeline.start(camera_config)
    device_object = profile.get_device()
    depth_scale = float(
        device_object.first_depth_sensor().get_depth_scale()
    )
    align = rs.align(rs.stream.color)
    log_handle = open_jsonl(args.jsonl)

    print("Camera:", device_object.get_info(rs.camera_info.name))
    print("Serial:", device_object.get_info(rs.camera_info.serial_number))
    print("Depth scale:", depth_scale, "meters/unit")
    if not args.no_display:
        print("Press Q or Esc to quit.")

    processed_frames = 0
    previous_time = time.perf_counter()
    smoothed_fps = 0.0

    try:
        for _ in range(30):
            pipeline.wait_for_frames()

        while True:
            frames = pipeline.wait_for_frames()
            aligned = align.process(frames)
            color_frame = aligned.get_color_frame()
            depth_frame = aligned.get_depth_frame()
            if not color_frame or not depth_frame:
                continue

            color_image = np.asanyarray(color_frame.get_data())
            depth_image = np.asanyarray(depth_frame.get_data())
            if depth_image.ndim == 3 and depth_image.shape[2] == 1:
                depth_image = depth_image[:, :, 0]
            color_intrinsics = (
                color_frame.profile.as_video_stream_profile().get_intrinsics()
            )
            intrinsics = intrinsics_from_realsense(color_intrinsics)

            report, annotated = make_frame_report(
                model=model,
                color_image=color_image,
                depth_image=depth_image,
                depth_scale=depth_scale,
                intrinsics=intrinsics,
                geometry_config=geometry_config,
                imgsz=args.imgsz,
                conf=args.conf,
                device=device,
                frame_number=int(color_frame.get_frame_number()),
            )
            processed_frames += 1

            now = time.perf_counter()
            instantaneous_fps = 1.0 / max(now - previous_time, 1e-9)
            previous_time = now
            smoothed_fps = (
                instantaneous_fps
                if smoothed_fps == 0
                else smoothed_fps * 0.85 + instantaneous_fps * 0.15
            )
            report["processing_fps"] = smoothed_fps

            if (
                processed_frames == 1
                or processed_frames % args.print_every == 0
            ):
                print(concise_console_report(report, smoothed_fps))
            if log_handle is not None:
                log_handle.write(
                    json.dumps(report, ensure_ascii=False) + "\n"
                )
                log_handle.flush()

            if not args.no_display:
                depth_config = geometry_config["depth"]
                depth_visual = colorize_depth(
                    depth_raw=depth_image,
                    depth_scale=depth_scale,
                    minimum_m=float(depth_config["minimum_m"]),
                    maximum_m=float(depth_config["maximum_m"]),
                )
                color_display = cv2.resize(
                    annotated,
                    (DISPLAY_WIDTH, DISPLAY_HEIGHT),
                    interpolation=cv2.INTER_AREA,
                )
                depth_display = cv2.resize(
                    depth_visual,
                    (DISPLAY_WIDTH, DISPLAY_HEIGHT),
                    interpolation=cv2.INTER_NEAREST,
                )
                cv2.imshow(
                    "SURF_26 | Real-time XYZ and Diameter",
                    np.hstack((color_display, depth_display)),
                )
                key = cv2.waitKey(1) & 0xFF
                if key in (ord("q"), 27):
                    break

            if args.max_frames and processed_frames >= args.max_frames:
                break
    finally:
        if log_handle is not None:
            log_handle.close()
        pipeline.stop()
        cv2.destroyAllWindows()


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("\nStopped by user.")
        sys.exit(130)
