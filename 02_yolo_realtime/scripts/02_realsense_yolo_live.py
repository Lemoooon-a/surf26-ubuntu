"""Run a pretrained or custom YOLO segmentation model on RealSense frames."""

from __future__ import annotations

import argparse
from collections import deque
from pathlib import Path
import time

import cv2
import numpy as np
import pyrealsense2 as rs
import torch
from ultralytics import YOLO


STEP_DIRECTORY = Path(__file__).resolve().parents[1]
DEFAULT_MODEL_PATH = STEP_DIRECTORY / "models" / "yolo26s-seg.pt"
DISPLAY_WIDTH = 640
DISPLAY_HEIGHT = 360


def parse_arguments() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Show RealSense RGB segmentation and aligned depth."
    )
    parser.add_argument(
        "--weights",
        type=Path,
        default=DEFAULT_MODEL_PATH,
        help="Pretrained or custom segmentation weights (.pt)",
    )
    parser.add_argument("--imgsz", type=int, default=640)
    parser.add_argument("--conf", type=float, default=0.30)
    parser.add_argument(
        "--serial",
        default="941322072692",
        help="RealSense serial number; use an empty string for any device",
    )
    return parser.parse_args()


def main() -> None:
    args = parse_arguments()
    weights_path = args.weights.resolve()
    if not weights_path.exists():
        raise FileNotFoundError(f"Model not found: {weights_path}")
    if not 0.0 <= args.conf <= 1.0:
        raise ValueError("--conf must be between 0 and 1")

    compute_device: int | str = 0 if torch.cuda.is_available() else "cpu"
    print("Loading model:", weights_path)
    print("Compute device:", compute_device)
    model = YOLO(str(weights_path))
    if model.task != "segment":
        raise ValueError(
            f"Expected segmentation weights, but model task is {model.task}"
        )
    print("Classes:", model.names)

    pipeline = rs.pipeline()
    config = rs.config()
    if args.serial:
        config.enable_device(args.serial)
    config.enable_stream(rs.stream.depth, 848, 480, rs.format.z16, 30)
    config.enable_stream(rs.stream.color, 1280, 720, rs.format.bgr8, 30)

    print("Starting RealSense...")
    profile = pipeline.start(config)
    device = profile.get_device()
    align = rs.align(rs.stream.color)

    print("Camera:", device.get_info(rs.camera_info.name))
    print("Serial:", device.get_info(rs.camera_info.serial_number))
    print("Press Q or Esc to quit.")

    frame_times: deque[float] = deque(maxlen=20)

    try:
        for _ in range(30):
            pipeline.wait_for_frames()

        while True:
            loop_start = time.perf_counter()
            frames = pipeline.wait_for_frames()
            aligned_frames = align.process(frames)

            color_frame = aligned_frames.get_color_frame()
            depth_frame = aligned_frames.get_depth_frame()
            if not color_frame or not depth_frame:
                continue

            color_image = np.asanyarray(color_frame.get_data())
            depth_image = np.asanyarray(depth_frame.get_data())

            result = model.predict(
                source=color_image,
                imgsz=args.imgsz,
                conf=args.conf,
                device=compute_device,
                verbose=False,
            )[0]
            annotated_image = result.plot()

            depth_visual = cv2.convertScaleAbs(depth_image, alpha=0.03)
            depth_visual = cv2.applyColorMap(
                depth_visual,
                cv2.COLORMAP_JET,
            )

            frame_time = time.perf_counter() - loop_start
            frame_times.append(frame_time)
            average_time = sum(frame_times) / len(frame_times)
            processing_fps = 1.0 / average_time if average_time > 0 else 0.0
            inference_ms = float(result.speed.get("inference", 0.0))
            instance_count = (
                len(result.boxes) if result.boxes is not None else 0
            )

            cv2.putText(
                annotated_image,
                (
                    f"{weights_path.stem} | {compute_device} | "
                    f"instances {instance_count} | "
                    f"inference {inference_ms:.1f} ms | "
                    f"loop {processing_fps:.1f} FPS"
                ),
                (20, 40),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.72,
                (0, 255, 0),
                2,
                cv2.LINE_AA,
            )

            annotated_display = cv2.resize(
                annotated_image,
                (DISPLAY_WIDTH, DISPLAY_HEIGHT),
                interpolation=cv2.INTER_AREA,
            )
            depth_display = cv2.resize(
                depth_visual,
                (DISPLAY_WIDTH, DISPLAY_HEIGHT),
                interpolation=cv2.INTER_NEAREST,
            )
            cv2.putText(
                annotated_display,
                "CUSTOM YOLO INSTANCE SEGMENTATION",
                (20, DISPLAY_HEIGHT - 20),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.65,
                (0, 255, 0),
                2,
                cv2.LINE_AA,
            )
            cv2.putText(
                depth_display,
                "ALIGNED DEPTH",
                (20, DISPLAY_HEIGHT - 20),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.8,
                (255, 255, 255),
                2,
                cv2.LINE_AA,
            )

            cv2.imshow(
                "SURF_26 | RealSense + Custom YOLO Segmentation",
                np.hstack((annotated_display, depth_display)),
            )
            key = cv2.waitKey(1) & 0xFF
            if key in (ord("q"), 27):
                break
    finally:
        pipeline.stop()
        cv2.destroyAllWindows()


if __name__ == "__main__":
    main()
