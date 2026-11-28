"""Headless D435i RGB-D, alignment, timestamp and deprojection smoke test."""

from __future__ import annotations

import argparse
import json

import numpy as np
import pyrealsense2 as rs


def parse_arguments() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Validate aligned RealSense RGB-D geometry without a GUI."
    )
    parser.add_argument(
        "--serial",
        default="",
        help="RealSense serial number; empty selects any connected device",
    )
    parser.add_argument(
        "--warmup-frames",
        type=int,
        default=15,
        help="Frames to discard before reporting",
    )
    parser.add_argument("--timeout-ms", type=int, default=5000)
    return parser.parse_args()


def intrinsics_dict(value: rs.intrinsics) -> dict[str, object]:
    return {
        "width": int(value.width),
        "height": int(value.height),
        "fx": float(value.fx),
        "fy": float(value.fy),
        "ppx": float(value.ppx),
        "ppy": float(value.ppy),
        "distortion_model": str(value.model),
        "coefficients": [float(item) for item in value.coeffs],
    }


def main() -> None:
    args = parse_arguments()
    if args.warmup_frames < 0:
        raise ValueError("--warmup-frames must be zero or positive")
    if args.timeout_ms <= 0:
        raise ValueError("--timeout-ms must be positive")

    pipeline = rs.pipeline()
    config = rs.config()
    if args.serial:
        config.enable_device(args.serial)
    config.enable_stream(rs.stream.depth, 848, 480, rs.format.z16, 30)
    config.enable_stream(rs.stream.color, 1280, 720, rs.format.bgr8, 30)

    profile = pipeline.start(config)
    try:
        align = rs.align(rs.stream.color)
        aligned = None
        for _ in range(max(1, args.warmup_frames + 1)):
            frames = pipeline.wait_for_frames(args.timeout_ms)
            aligned = align.process(frames)
        assert aligned is not None

        color_frame = aligned.get_color_frame()
        depth_frame = aligned.get_depth_frame()
        if not color_frame or not depth_frame:
            raise RuntimeError("aligned color or depth frame is missing")

        color = np.asanyarray(color_frame.get_data())
        depth = np.asanyarray(depth_frame.get_data())
        if color.shape != (720, 1280, 3) or color.dtype != np.uint8:
            raise RuntimeError(f"unexpected color frame: {color.shape} {color.dtype}")
        if depth.shape != color.shape[:2] or depth.dtype != np.uint16:
            raise RuntimeError(f"unexpected aligned depth: {depth.shape} {depth.dtype}")

        device = profile.get_device()
        depth_scale = float(device.first_depth_sensor().get_depth_scale())
        intrinsics = (
            color_frame.profile.as_video_stream_profile().get_intrinsics()
        )
        center = [intrinsics.width // 2, intrinsics.height // 2]
        center_depth_m = float(depth_frame.get_distance(*center))
        if center_depth_m > 0.0:
            center_xyz_m = [
                float(value)
                for value in rs.rs2_deproject_pixel_to_point(
                    intrinsics,
                    center,
                    center_depth_m,
                )
            ]
        else:
            center_xyz_m = None

        report = {
            "status": "PASS",
            "device": {
                "name": device.get_info(rs.camera_info.name),
                "serial": device.get_info(rs.camera_info.serial_number),
                "firmware": device.get_info(rs.camera_info.firmware_version),
                "usb": (
                    device.get_info(rs.camera_info.usb_type_descriptor)
                    if device.supports(rs.camera_info.usb_type_descriptor)
                    else "unknown"
                ),
            },
            "color": {"shape": list(color.shape), "dtype": str(color.dtype)},
            "aligned_depth": {
                "shape": list(depth.shape),
                "dtype": str(depth.dtype),
                "valid_ratio": float(np.count_nonzero(depth) / depth.size),
            },
            "depth_scale_meters_per_unit": depth_scale,
            "intrinsics": intrinsics_dict(intrinsics),
            "timestamps_ms": {
                "color": float(color_frame.get_timestamp()),
                "depth": float(depth_frame.get_timestamp()),
            },
            "frame_numbers": {
                "color": int(color_frame.get_frame_number()),
                "depth": int(depth_frame.get_frame_number()),
            },
            "lookup": {
                "pixel_xy": center,
                "depth_m": center_depth_m,
                "xyz_m": center_xyz_m,
                "coordinate_frame": (
                    "camera_color_optical_frame: +X right, +Y down, +Z forward"
                ),
            },
        }
        print(json.dumps(report, ensure_ascii=False, indent=2))
    finally:
        pipeline.stop()


if __name__ == "__main__":
    main()
