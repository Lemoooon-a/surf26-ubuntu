"""Capture paired color, aligned raw depth, visualization, and metadata."""

from datetime import datetime
import json
from pathlib import Path

import cv2
import numpy as np
import pyrealsense2 as rs


STEP_DIRECTORY = Path(__file__).resolve().parents[1]
OUTPUT_DIRECTORY = STEP_DIRECTORY / "output"
COLOR_DIRECTORY = OUTPUT_DIRECTORY / "color"
DEPTH_DIRECTORY = OUTPUT_DIRECTORY / "depth"
DEPTH_VISUAL_DIRECTORY = OUTPUT_DIRECTORY / "depth_visual"
METADATA_DIRECTORY = OUTPUT_DIRECTORY / "metadata"
DISPLAY_WIDTH = 640
DISPLAY_HEIGHT = 360
DEPTH_PATCH_RADIUS = 5


def create_output_directories() -> None:
    for directory in (
        COLOR_DIRECTORY,
        DEPTH_DIRECTORY,
        DEPTH_VISUAL_DIRECTORY,
        METADATA_DIRECTORY,
    ):
        directory.mkdir(parents=True, exist_ok=True)


def count_complete_capture_groups() -> int:
    """Count stems that exist in all four output directories."""
    color_stems = {path.stem for path in COLOR_DIRECTORY.glob("*.jpg")}
    depth_stems = {path.stem for path in DEPTH_DIRECTORY.glob("*.png")}
    depth_visual_stems = {
        path.stem for path in DEPTH_VISUAL_DIRECTORY.glob("*.jpg")
    }
    metadata_stems = {path.stem for path in METADATA_DIRECTORY.glob("*.json")}
    complete_stems = (
        color_stems
        & depth_stems
        & depth_visual_stems
        & metadata_stems
    )
    return len(complete_stems)


def intrinsics_to_dictionary(intrinsics: rs.intrinsics) -> dict:
    return {
        "width": intrinsics.width,
        "height": intrinsics.height,
        "fx": intrinsics.fx,
        "fy": intrinsics.fy,
        "ppx": intrinsics.ppx,
        "ppy": intrinsics.ppy,
        "distortion_model": str(intrinsics.model),
        "coefficients": list(intrinsics.coeffs),
    }


def median_depth_meters(
    depth_image: np.ndarray,
    center_x: int,
    center_y: int,
    depth_scale: float,
) -> float:
    """Return median valid depth around the image center."""
    x0 = max(0, center_x - DEPTH_PATCH_RADIUS)
    x1 = min(depth_image.shape[1], center_x + DEPTH_PATCH_RADIUS + 1)
    y0 = max(0, center_y - DEPTH_PATCH_RADIUS)
    y1 = min(depth_image.shape[0], center_y + DEPTH_PATCH_RADIUS + 1)
    patch = depth_image[y0:y1, x0:x1]
    valid_values = patch[patch > 0]
    if valid_values.size == 0:
        return 0.0
    return float(np.median(valid_values) * depth_scale)


def main() -> None:
    create_output_directories()

    pipeline = rs.pipeline()
    config = rs.config()
    config.enable_stream(rs.stream.depth, 848, 480, rs.format.z16, 30)
    config.enable_stream(rs.stream.color, 1280, 720, rs.format.bgr8, 30)

    print("正在启动 RealSense...")
    profile = pipeline.start(config)
    device = profile.get_device()
    depth_sensor = device.first_depth_sensor()
    depth_scale = depth_sensor.get_depth_scale()
    align = rs.align(rs.stream.color)

    device_name = device.get_info(rs.camera_info.name)
    serial = device.get_info(rs.camera_info.serial_number)
    firmware = device.get_info(rs.camera_info.firmware_version)
    usb_type = (
        device.get_info(rs.camera_info.usb_type_descriptor)
        if device.supports(rs.camera_info.usb_type_descriptor)
        else "不可用"
    )

    print("设备：", device_name)
    print("序列号：", serial)
    print("固件：", firmware)
    print("USB：", usb_type)
    print("深度比例：", depth_scale, "米/单位")
    print("按 S 保存一组数据；按 Q 或 Esc 退出。")

    capture_count = count_complete_capture_groups()
    last_saved_stem = ""
    print("已有完整数据组：", capture_count)

    try:
        for _ in range(30):
            pipeline.wait_for_frames()

        while True:
            frames = pipeline.wait_for_frames()
            aligned_frames = align.process(frames)

            color_frame = aligned_frames.get_color_frame()
            depth_frame = aligned_frames.get_depth_frame()
            if not color_frame or not depth_frame:
                continue

            color_image = np.asanyarray(color_frame.get_data())
            depth_image = np.asanyarray(depth_frame.get_data())

            depth_visual = cv2.convertScaleAbs(depth_image, alpha=0.03)
            depth_visual = cv2.applyColorMap(depth_visual, cv2.COLORMAP_JET)

            display_color = color_image.copy()
            center_x = color_image.shape[1] // 2
            center_y = color_image.shape[0] // 2
            center_depth_m = median_depth_meters(
                depth_image,
                center_x,
                center_y,
                depth_scale,
            )
            valid_depth_ratio = float(np.count_nonzero(depth_image) / depth_image.size)

            cv2.drawMarker(
                display_color,
                (center_x, center_y),
                (0, 255, 0),
                cv2.MARKER_CROSS,
                24,
                2,
            )
            cv2.putText(
                display_color,
                "S: save   Q/Esc: quit",
                (20, 40),
                cv2.FONT_HERSHEY_SIMPLEX,
                1.0,
                (0, 255, 0),
                2,
            )
            depth_text = (
                f"Center depth: {center_depth_m:.3f} m"
                if center_depth_m > 0
                else "Center depth: invalid"
            )
            cv2.putText(
                display_color,
                depth_text,
                (20, 80),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.9,
                (0, 255, 0),
                2,
            )
            cv2.putText(
                display_color,
                f"Valid depth: {valid_depth_ratio * 100:.1f}%   Saved: {capture_count}",
                (20, 120),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.8,
                (0, 255, 0),
                2,
            )
            if last_saved_stem:
                cv2.putText(
                    display_color,
                    f"Last saved: {last_saved_stem}",
                    (20, 160),
                    cv2.FONT_HERSHEY_SIMPLEX,
                    0.65,
                    (0, 255, 255),
                    2,
                )
            color_display = cv2.resize(
                display_color,
                (DISPLAY_WIDTH, DISPLAY_HEIGHT),
                interpolation=cv2.INTER_AREA,
            )
            depth_display = cv2.resize(
                depth_visual,
                (DISPLAY_WIDTH, DISPLAY_HEIGHT),
                interpolation=cv2.INTER_NEAREST,
            )
            cv2.putText(
                color_display,
                "COLOR",
                (20, DISPLAY_HEIGHT - 20),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.8,
                (0, 255, 0),
                2,
            )
            cv2.putText(
                depth_display,
                "ALIGNED DEPTH",
                (20, DISPLAY_HEIGHT - 20),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.8,
                (255, 255, 255),
                2,
            )
            combined = np.hstack((color_display, depth_display))
            cv2.imshow("RealSense Test Capture", combined)

            key = cv2.waitKey(1) & 0xFF
            if key == ord("s"):
                capture_count += 1
                timestamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")[:-3]
                stem = f"{timestamp}_{capture_count:04d}"

                color_path = COLOR_DIRECTORY / f"{stem}.jpg"
                depth_path = DEPTH_DIRECTORY / f"{stem}.png"
                depth_visual_path = DEPTH_VISUAL_DIRECTORY / f"{stem}.jpg"
                metadata_path = METADATA_DIRECTORY / f"{stem}.json"

                cv2.imwrite(
                    str(color_path),
                    color_image,
                    [cv2.IMWRITE_JPEG_QUALITY, 95],
                )
                cv2.imwrite(str(depth_path), depth_image)
                cv2.imwrite(
                    str(depth_visual_path),
                    depth_visual,
                    [cv2.IMWRITE_JPEG_QUALITY, 95],
                )

                intrinsics = (
                    depth_frame.profile.as_video_stream_profile().get_intrinsics()
                )
                metadata = {
                    "device_name": device_name,
                    "serial_number": serial,
                    "firmware_version": firmware,
                    "usb_type": usb_type,
                    "depth_scale_meters_per_unit": depth_scale,
                    "color_frame_number": color_frame.get_frame_number(),
                    "depth_frame_number": depth_frame.get_frame_number(),
                    "frame_timestamp_ms": depth_frame.get_timestamp(),
                    "capture_index": capture_count,
                    "center_median_depth_m": center_depth_m,
                    "valid_depth_ratio": valid_depth_ratio,
                    "aligned_depth_intrinsics": intrinsics_to_dictionary(intrinsics),
                    "color_file": color_path.name,
                    "depth_file": depth_path.name,
                }

                metadata_path.write_text(
                    json.dumps(metadata, ensure_ascii=False, indent=2),
                    encoding="utf-8",
                )
                last_saved_stem = stem
                print("已保存：", stem)

            elif key in (ord("q"), 27):
                break
    finally:
        pipeline.stop()
        cv2.destroyAllWindows()


if __name__ == "__main__":
    main()
