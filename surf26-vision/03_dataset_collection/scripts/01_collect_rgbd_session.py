"""Collect synchronized RGB and color-aligned depth data by capture session.

The saved RGB file is always clean: preview overlays are never written into it.
Raw aligned depth is stored as uint16 PNG and must not be replaced by the
colored depth visualization.
"""

from __future__ import annotations

import argparse
import csv
from datetime import datetime
import json
import os
from pathlib import Path
import re
import time
from typing import Any

import cv2
import numpy as np
import pyrealsense2 as rs


STEP_DIRECTORY = Path(__file__).resolve().parents[1]
DEFAULT_CONFIG_PATH = STEP_DIRECTORY / "config" / "capture_config.json"
SESSIONS_DIRECTORY = STEP_DIRECTORY / "data" / "sessions"
SESSION_NAME_PATTERN = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_-]{0,63}$")
MANIFEST_FIELDS = [
    "session",
    "capture_index",
    "stem",
    "captured_at",
    "sample_type",
    "condition",
    "rgb_file",
    "depth_file",
    "depth_visual_file",
    "metadata_file",
    "sharpness_laplacian",
    "brightness_mean",
    "dark_pixel_ratio",
    "saturated_pixel_ratio",
    "valid_depth_ratio",
    "center_depth_m",
]


def parse_arguments() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Collect paired RealSense RGB-D data for one scene/session."
    )
    parser.add_argument(
        "--session",
        help="ASCII session name, for example tray01_normal_light01",
    )
    parser.add_argument(
        "--condition",
        default="normal",
        help="Scene condition, for example normal, mild_motion, low_light",
    )
    parser.add_argument("--notes", default="", help="Optional session notes")
    parser.add_argument(
        "--config",
        type=Path,
        default=DEFAULT_CONFIG_PATH,
        help="Capture configuration JSON",
    )
    parser.add_argument(
        "--headless-captures",
        type=int,
        default=0,
        help=(
            "Save this many positive captures without opening a window; "
            "zero keeps the interactive GUI"
        ),
    )
    return parser.parse_args()


def get_session_name(argument_value: str | None) -> str:
    session_name = argument_value
    if not session_name:
        session_name = input(
            "Session name (ASCII, e.g. tray01_normal_light01): "
        ).strip()
    if not SESSION_NAME_PATTERN.fullmatch(session_name):
        raise ValueError(
            "Session name must use 1-64 ASCII letters, numbers, '_' or '-', "
            "and must start with a letter or number."
        )
    return session_name


def load_config(path: Path) -> dict[str, Any]:
    if not path.exists():
        raise FileNotFoundError(f"Config file not found: {path}")
    return json.loads(path.read_text(encoding="utf-8"))


def safe_device_info(device: rs.device, field: rs.camera_info) -> str:
    return device.get_info(field) if device.supports(field) else "unknown"


def intrinsics_to_dict(intrinsics: rs.intrinsics) -> dict[str, Any]:
    return {
        "width": int(intrinsics.width),
        "height": int(intrinsics.height),
        "fx": float(intrinsics.fx),
        "fy": float(intrinsics.fy),
        "ppx": float(intrinsics.ppx),
        "ppy": float(intrinsics.ppy),
        "distortion_model": str(intrinsics.model),
        "coefficients": [float(value) for value in intrinsics.coeffs],
    }


def frame_metadata(frame: rs.frame) -> dict[str, float]:
    result: dict[str, float] = {}
    candidates = {
        "actual_exposure": rs.frame_metadata_value.actual_exposure,
        "gain_level": rs.frame_metadata_value.gain_level,
        "white_balance": rs.frame_metadata_value.white_balance,
    }
    for name, key in candidates.items():
        try:
            if frame.supports_frame_metadata(key):
                result[name] = float(frame.get_frame_metadata(key))
        except RuntimeError:
            pass
    return result


def create_session_directories(session_directory: Path) -> dict[str, Path]:
    directories = {
        "rgb": session_directory / "rgb",
        "depth": session_directory / "depth",
        "depth_visual": session_directory / "depth_visual",
        "metadata": session_directory / "metadata",
    }
    for directory in directories.values():
        directory.mkdir(parents=True, exist_ok=True)
    return directories


def complete_stems(directories: dict[str, Path]) -> set[str]:
    rgb = {path.stem for path in directories["rgb"].glob("*.jpg")}
    depth = {path.stem for path in directories["depth"].glob("*.png")}
    visual = {
        path.stem for path in directories["depth_visual"].glob("*.jpg")
    }
    metadata = {
        path.stem for path in directories["metadata"].glob("*.json")
    }
    return rgb & depth & visual & metadata


def next_capture_index(session_name: str, stems: set[str]) -> int:
    prefix = f"{session_name}_"
    indices: list[int] = []
    for stem in stems:
        if stem.startswith(prefix):
            suffix = stem[len(prefix) :]
            if suffix.isdigit():
                indices.append(int(suffix))
    return max(indices, default=0) + 1


def atomic_write_bytes(path: Path, content: bytes) -> None:
    temporary_path = path.with_name(f".{path.name}.tmp")
    temporary_path.write_bytes(content)
    os.replace(temporary_path, path)


def encode_image(extension: str, image: np.ndarray, params: list[int]) -> bytes:
    success, encoded = cv2.imencode(extension, image, params)
    if not success:
        raise RuntimeError(f"OpenCV could not encode image as {extension}")
    return encoded.tobytes()


def atomic_write_json(path: Path, value: dict[str, Any]) -> None:
    content = json.dumps(value, ensure_ascii=False, indent=2).encode("utf-8")
    atomic_write_bytes(path, content)


def append_manifest_row(path: Path, row: dict[str, Any]) -> None:
    file_exists = path.exists() and path.stat().st_size > 0
    with path.open("a", newline="", encoding="utf-8-sig") as handle:
        writer = csv.DictWriter(handle, fieldnames=MANIFEST_FIELDS)
        if not file_exists:
            writer.writeheader()
        writer.writerow({field: row.get(field, "") for field in MANIFEST_FIELDS})
        handle.flush()
        os.fsync(handle.fileno())


def calculate_image_quality(color_image: np.ndarray) -> dict[str, float]:
    gray = cv2.cvtColor(color_image, cv2.COLOR_BGR2GRAY)
    return {
        "sharpness_laplacian": float(cv2.Laplacian(gray, cv2.CV_64F).var()),
        "brightness_mean": float(gray.mean()),
        "dark_pixel_ratio": float(np.mean(gray < 25)),
        "saturated_pixel_ratio": float(np.mean(gray > 245)),
    }


def calculate_depth_quality(
    depth_image: np.ndarray,
    depth_scale: float,
    minimum_m: float,
    maximum_m: float,
    center_patch_radius: int,
) -> dict[str, float]:
    depth_m = depth_image.astype(np.float32) * depth_scale
    valid = (depth_m >= minimum_m) & (depth_m <= maximum_m)
    center_x = depth_image.shape[1] // 2
    center_y = depth_image.shape[0] // 2
    radius = center_patch_radius
    patch = depth_m[
        max(0, center_y - radius) : min(depth_image.shape[0], center_y + radius + 1),
        max(0, center_x - radius) : min(depth_image.shape[1], center_x + radius + 1),
    ]
    patch_valid = patch[(patch >= minimum_m) & (patch <= maximum_m)]
    center_depth = float(np.median(patch_valid)) if patch_valid.size else 0.0
    return {
        "valid_depth_ratio": float(np.mean(valid)),
        "center_depth_m": center_depth,
    }


def make_depth_visual(
    depth_image: np.ndarray,
    depth_scale: float,
    minimum_m: float,
    maximum_m: float,
) -> np.ndarray:
    depth_m = depth_image.astype(np.float32) * depth_scale
    valid = (depth_m >= minimum_m) & (depth_m <= maximum_m)
    normalized = np.zeros(depth_image.shape, dtype=np.uint8)
    clipped = np.clip(depth_m, minimum_m, maximum_m)
    normalized[valid] = (
        (maximum_m - clipped[valid]) / (maximum_m - minimum_m) * 255.0
    ).astype(np.uint8)
    visual = cv2.applyColorMap(normalized, cv2.COLORMAP_JET)
    visual[~valid] = (0, 0, 0)
    return visual


def make_white_foreground_mask(
    color_image: np.ndarray,
    analysis_config: dict[str, Any],
) -> np.ndarray:
    """Segment pale/white foreground from a mainly brown background."""
    hsv = cv2.cvtColor(color_image, cv2.COLOR_BGR2HSV)
    lab = cv2.cvtColor(color_image, cv2.COLOR_BGR2LAB)

    saturation = hsv[:, :, 1]
    value = hsv[:, :, 2]
    lab_lightness = lab[:, :, 0]
    lab_a = lab[:, :, 1].astype(np.float32) - 128.0
    lab_b = lab[:, :, 2].astype(np.float32) - 128.0
    lab_chroma = np.hypot(lab_a, lab_b)

    hsv_white = (
        (saturation <= int(analysis_config["white_max_saturation"]))
        & (value >= int(analysis_config["white_min_value"]))
    )
    lab_white = (
        (
            lab_lightness
            >= int(analysis_config["white_min_lab_lightness"])
        )
        & (lab_chroma <= float(analysis_config["white_max_lab_chroma"]))
    )
    foreground = np.where(hsv_white | lab_white, 255, 0).astype(np.uint8)

    kernel_size = max(3, int(analysis_config["morphology_kernel_pixels"]))
    if kernel_size % 2 == 0:
        kernel_size += 1
    kernel = cv2.getStructuringElement(
        cv2.MORPH_ELLIPSE,
        (kernel_size, kernel_size),
    )
    foreground = cv2.morphologyEx(
        foreground,
        cv2.MORPH_OPEN,
        kernel,
    )
    foreground = cv2.morphologyEx(
        foreground,
        cv2.MORPH_CLOSE,
        kernel,
        iterations=2,
    )
    return foreground


def robust_circle_depth(
    depth_image: np.ndarray,
    depth_scale: float,
    foreground_mask: np.ndarray,
    center_x: int,
    center_y: int,
    radius: int,
    analysis_config: dict[str, Any],
) -> dict[str, Any]:
    """Return an outlier-filtered mean depth from the foreground circle core."""
    circle_mask = np.zeros(depth_image.shape, dtype=np.uint8)
    inner_radius = max(
        1,
        int(round(radius * float(analysis_config["depth_circle_inner_ratio"]))),
    )
    cv2.circle(
        circle_mask,
        (center_x, center_y),
        inner_radius,
        255,
        -1,
        cv2.LINE_8,
    )

    depth_m = depth_image.astype(np.float64) * depth_scale
    valid = (
        (circle_mask > 0)
        & (foreground_mask > 0)
        & (depth_image > 0)
        & (depth_m >= float(analysis_config["minimum_depth_m"]))
        & (depth_m <= float(analysis_config["maximum_depth_m"]))
    )
    values = depth_m[valid]
    minimum_pixels = int(analysis_config["minimum_valid_depth_pixels"])
    if values.size < minimum_pixels:
        return {
            "status": "INSUFFICIENT_VALID_DEPTH",
            "valid_depth_pixels": int(values.size),
        }

    median = float(np.median(values))
    mad = float(np.median(np.abs(values - median)))
    robust_sigma = 1.4826 * mad
    threshold = max(
        float(analysis_config["minimum_outlier_threshold_m"]),
        float(analysis_config["outlier_mad_scale"]) * robust_sigma,
    )
    filtered = values[np.abs(values - median) <= threshold]
    if filtered.size < minimum_pixels:
        return {
            "status": "INSUFFICIENT_DEPTH_AFTER_OUTLIER_FILTER",
            "valid_depth_pixels": int(values.size),
            "filtered_depth_pixels": int(filtered.size),
            "median_depth_m": median,
            "outlier_threshold_m": threshold,
        }

    ordered = np.sort(filtered)
    trim_fraction = float(analysis_config["trim_fraction"])
    trim_count = int(np.floor(ordered.size * trim_fraction))
    if trim_count > 0 and trim_count * 2 < ordered.size:
        averaged = ordered[trim_count:-trim_count]
    else:
        averaged = ordered
    return {
        "status": "OK",
        "z_m": float(np.mean(averaged)),
        "median_depth_m": median,
        "valid_depth_pixels": int(values.size),
        "filtered_depth_pixels": int(filtered.size),
        "averaged_depth_pixels": int(averaged.size),
        "outlier_threshold_m": threshold,
    }


def deproject_rgb_pixel(
    center_x: int,
    center_y: int,
    depth_m: float,
    color_intrinsics: dict[str, Any],
) -> list[float]:
    """Deproject an aligned-depth pixel into the RGB optical coordinate frame."""
    x_m = (
        (center_x - float(color_intrinsics["ppx"]))
        / float(color_intrinsics["fx"])
        * depth_m
    )
    y_m = (
        (center_y - float(color_intrinsics["ppy"]))
        / float(color_intrinsics["fy"])
        * depth_m
    )
    return [float(x_m), float(y_m), float(depth_m)]


def analyze_color_hough_circles(
    color_image: np.ndarray,
    depth_image: np.ndarray,
    depth_scale: float,
    color_intrinsics: dict[str, Any],
    analysis_config: dict[str, Any],
) -> tuple[dict[str, Any], np.ndarray]:
    """Find pale circular targets and select the one nearest image center."""
    foreground = make_white_foreground_mask(color_image, analysis_config)
    _, component_labels, component_stats, _ = cv2.connectedComponentsWithStats(
        foreground,
        connectivity=8,
    )
    gray = cv2.cvtColor(color_image, cv2.COLOR_BGR2GRAY)
    gray_blurred = cv2.GaussianBlur(gray, (9, 9), 2.0)
    mask_blurred = cv2.GaussianBlur(foreground, (9, 9), 2.0)
    hough_input = cv2.addWeighted(gray_blurred, 0.35, mask_blurred, 0.65, 0)

    detected = cv2.HoughCircles(
        hough_input,
        cv2.HOUGH_GRADIENT,
        dp=float(analysis_config["hough_dp"]),
        minDist=float(analysis_config["minimum_center_distance_pixels"]),
        param1=float(analysis_config["hough_canny_threshold"]),
        param2=float(analysis_config["hough_accumulator_threshold"]),
        minRadius=int(analysis_config["minimum_radius_pixels"]),
        maxRadius=int(analysis_config["maximum_radius_pixels"]),
    )

    height, width = depth_image.shape[:2]
    image_center_x = width / 2.0
    image_center_y = height / 2.0
    annotated = color_image.copy()
    overlay = annotated.copy()
    overlay[foreground > 0] = (0, 255, 255)
    cv2.addWeighted(overlay, 0.20, annotated, 0.80, 0, dst=annotated)

    candidates: list[dict[str, Any]] = []
    minimum_occupancy = float(
        analysis_config["minimum_foreground_occupancy"]
    )
    annulus_outer_ratio = float(
        analysis_config["surrounding_annulus_outer_ratio"]
    )
    minimum_background_ratio = float(
        analysis_config["minimum_surrounding_background_ratio"]
    )
    maximum_component_area_ratio = float(
        analysis_config["maximum_connected_component_circle_area_ratio"]
    )
    if detected is not None:
        rounded = np.round(detected[0]).astype(np.int32)
        for center_x, center_y, radius in rounded:
            if not (0 <= center_x < width and 0 <= center_y < height):
                continue
            circle_mask = np.zeros((height, width), dtype=np.uint8)
            cv2.circle(
                circle_mask,
                (int(center_x), int(center_y)),
                int(radius),
                255,
                -1,
                cv2.LINE_8,
            )
            circle_area = int(cv2.countNonZero(circle_mask))
            foreground_pixels = int(
                np.count_nonzero(
                    (circle_mask > 0) & (foreground > 0)
                )
            )
            occupancy = (
                foreground_pixels / circle_area if circle_area else 0.0
            )
            outer_mask = np.zeros((height, width), dtype=np.uint8)
            cv2.circle(
                outer_mask,
                (int(center_x), int(center_y)),
                int(round(radius * annulus_outer_ratio)),
                255,
                -1,
                cv2.LINE_8,
            )
            annulus = (outer_mask > 0) & (circle_mask == 0)
            surrounding_background_ratio = (
                float(np.mean(foreground[annulus] == 0))
                if np.any(annulus)
                else 0.0
            )
            component_label = int(component_labels[center_y, center_x])
            center_is_foreground = component_label > 0
            component_area = (
                int(component_stats[component_label, cv2.CC_STAT_AREA])
                if center_is_foreground
                else 0
            )
            component_circle_area_ratio = (
                component_area / circle_area if circle_area else 0.0
            )
            distance_to_center = float(
                np.hypot(
                    center_x - image_center_x,
                    center_y - image_center_y,
                )
            )
            candidate: dict[str, Any] = {
                "center_xy_pixels": [int(center_x), int(center_y)],
                "radius_pixels": int(radius),
                "foreground_occupancy": float(occupancy),
                "surrounding_background_ratio": (
                    surrounding_background_ratio
                ),
                "connected_component_area_pixels": component_area,
                "connected_component_circle_area_ratio": float(
                    component_circle_area_ratio
                ),
                "distance_to_image_center_pixels": distance_to_center,
                "status": "OK",
            }
            if occupancy < minimum_occupancy:
                candidate["status"] = "LOW_FOREGROUND_OCCUPANCY"
            elif not center_is_foreground:
                candidate["status"] = "CENTER_NOT_FOREGROUND"
            elif (
                surrounding_background_ratio < minimum_background_ratio
                and component_circle_area_ratio
                > maximum_component_area_ratio
            ):
                candidate["status"] = "LOW_SURROUNDING_BACKGROUND_RATIO"
            else:
                depth_result = robust_circle_depth(
                    depth_image=depth_image,
                    depth_scale=depth_scale,
                    foreground_mask=foreground,
                    center_x=int(center_x),
                    center_y=int(center_y),
                    radius=int(radius),
                    analysis_config=analysis_config,
                )
                candidate["depth"] = depth_result
                if depth_result["status"] != "OK":
                    candidate["status"] = depth_result["status"]
                else:
                    candidate["xyz_m"] = deproject_rgb_pixel(
                        center_x=int(center_x),
                        center_y=int(center_y),
                        depth_m=float(depth_result["z_m"]),
                        color_intrinsics=color_intrinsics,
                    )
            candidates.append(candidate)

    valid_candidates = [
        candidate for candidate in candidates if candidate["status"] == "OK"
    ]
    selected = (
        min(
            valid_candidates,
            key=lambda candidate: candidate[
                "distance_to_image_center_pixels"
            ],
        )
        if valid_candidates
        else None
    )

    for candidate in candidates:
        center = tuple(candidate["center_xy_pixels"])
        radius = int(candidate["radius_pixels"])
        color = (0, 200, 0) if candidate["status"] == "OK" else (0, 0, 255)
        thickness = 3
        if candidate is selected:
            color = (255, 255, 0)
            thickness = 5
        cv2.circle(annotated, center, radius, color, thickness, cv2.LINE_AA)
        cv2.circle(annotated, center, 4, color, -1, cv2.LINE_AA)
        label = f"occ={candidate['foreground_occupancy']:.2f}"
        if "xyz_m" in candidate:
            xyz = candidate["xyz_m"]
            label += f" Z={xyz[2]:.3f}m"
        cv2.putText(
            annotated,
            label,
            (max(0, center[0] - radius), max(24, center[1] - radius - 8)),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.55,
            color,
            2,
            cv2.LINE_AA,
        )

    result: dict[str, Any] = {
        "method": "white-color segmentation + Hough circles",
        "coordinate_system": (
            "RGB optical camera coordinates: +X right, +Y down, +Z forward"
        ),
        "foreground_ratio": float(np.mean(foreground > 0)),
        "candidate_count": len(candidates),
        "valid_circle_count": len(valid_candidates),
        "selected_circle": selected,
        "candidates": candidates,
    }
    return result, annotated


def put_status(
    color_display: np.ndarray,
    saved_count: int,
    next_index: int,
    sample_type: str,
    condition: str,
    quality: dict[str, float],
    blur_threshold: float,
    minimum_valid_depth_ratio: float,
    auto_enabled: bool,
) -> None:
    green = (0, 255, 0)
    yellow = (0, 255, 255)
    sharpness = quality["sharpness_laplacian"]
    valid_ratio = quality["valid_depth_ratio"]
    lines = [
        "S/Space: positive   N: negative   H: save + Hough XYZ",
        "A: auto capture   Q/Esc: quit",
        f"Saved: {saved_count}   Next: {next_index:06d}   Type: {sample_type}",
        f"Condition: {condition}   Auto: {'ON' if auto_enabled else 'OFF'}",
        (
            f"Sharpness: {sharpness:.1f}"
            f"{' [CHECK BLUR]' if sharpness < blur_threshold else ''}"
        ),
        (
            f"Valid depth: {valid_ratio * 100:.1f}%"
            f"{' [LOW]' if valid_ratio < minimum_valid_depth_ratio else ''}"
            f"   Center: {quality['center_depth_m']:.3f} m"
        ),
    ]
    for index, line in enumerate(lines):
        color = yellow if "[" in line else green
        cv2.putText(
            color_display,
            line,
            (16, 28 + index * 30),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.60,
            color,
            2,
            cv2.LINE_AA,
        )


def save_capture(
    *,
    session_name: str,
    condition: str,
    sample_type: str,
    capture_index: int,
    directories: dict[str, Path],
    manifest_path: Path,
    color_image: np.ndarray,
    depth_image: np.ndarray,
    depth_visual: np.ndarray,
    quality: dict[str, float],
    device_metadata: dict[str, Any],
    stream_metadata: dict[str, Any],
    color_frame: rs.video_frame,
    depth_frame: rs.depth_frame,
    config: dict[str, Any],
    color_hough_analysis: dict[str, Any] | None = None,
) -> str:
    stem = f"{session_name}_{capture_index:06d}"
    paths = {
        "rgb": directories["rgb"] / f"{stem}.jpg",
        "depth": directories["depth"] / f"{stem}.png",
        "depth_visual": directories["depth_visual"] / f"{stem}.jpg",
        "metadata": directories["metadata"] / f"{stem}.json",
    }
    if any(path.exists() for path in paths.values()):
        raise FileExistsError(f"Refusing to overwrite an existing capture: {stem}")

    capture_config = config["capture"]
    created_paths: list[Path] = []
    try:
        rgb_bytes = encode_image(
            ".jpg",
            color_image,
            [cv2.IMWRITE_JPEG_QUALITY, int(capture_config["jpeg_quality"])],
        )
        atomic_write_bytes(paths["rgb"], rgb_bytes)
        created_paths.append(paths["rgb"])

        depth_bytes = encode_image(
            ".png",
            depth_image,
            [cv2.IMWRITE_PNG_COMPRESSION, int(capture_config["png_compression"])],
        )
        atomic_write_bytes(paths["depth"], depth_bytes)
        created_paths.append(paths["depth"])

        visual_bytes = encode_image(
            ".jpg",
            depth_visual,
            [cv2.IMWRITE_JPEG_QUALITY, int(capture_config["jpeg_quality"])],
        )
        atomic_write_bytes(paths["depth_visual"], visual_bytes)
        created_paths.append(paths["depth_visual"])

        captured_at = datetime.now().astimezone().isoformat(timespec="milliseconds")
        metadata = {
            "schema_version": 1,
            "session": session_name,
            "capture_index": capture_index,
            "stem": stem,
            "captured_at": captured_at,
            "sample_type": sample_type,
            "condition": condition,
            "device": device_metadata,
            "streams": stream_metadata,
            "frames": {
                "color_frame_number": int(color_frame.get_frame_number()),
                "depth_frame_number": int(depth_frame.get_frame_number()),
                "color_timestamp_ms": float(color_frame.get_timestamp()),
                "depth_timestamp_ms": float(depth_frame.get_timestamp()),
                "color_metadata": frame_metadata(color_frame),
                "depth_metadata": frame_metadata(depth_frame),
            },
            "quality": quality,
            "files": {
                "rgb": paths["rgb"].relative_to(manifest_path.parent).as_posix(),
                "depth": paths["depth"].relative_to(manifest_path.parent).as_posix(),
                "depth_visual": paths["depth_visual"]
                .relative_to(manifest_path.parent)
                .as_posix(),
                "metadata": paths["metadata"]
                .relative_to(manifest_path.parent)
                .as_posix(),
            },
        }
        if color_hough_analysis is not None:
            metadata["analysis"] = {
                "color_hough": color_hough_analysis,
            }
        atomic_write_json(paths["metadata"], metadata)
        created_paths.append(paths["metadata"])

        manifest_row = {
            "session": session_name,
            "capture_index": capture_index,
            "stem": stem,
            "captured_at": captured_at,
            "sample_type": sample_type,
            "condition": condition,
            "rgb_file": metadata["files"]["rgb"],
            "depth_file": metadata["files"]["depth"],
            "depth_visual_file": metadata["files"]["depth_visual"],
            "metadata_file": metadata["files"]["metadata"],
            **quality,
        }
        append_manifest_row(manifest_path, manifest_row)
    except Exception:
        for path in created_paths:
            path.unlink(missing_ok=True)
        raise
    return stem


def main() -> None:
    args = parse_arguments()
    if args.headless_captures < 0:
        raise ValueError("--headless-captures must be zero or positive")
    config = load_config(args.config)
    session_name = get_session_name(args.session)
    session_directory = SESSIONS_DIRECTORY / session_name
    directories = create_session_directories(session_directory)
    manifest_path = session_directory / "manifest.csv"
    session_info_path = session_directory / "session.json"

    camera_config = config["camera"]
    preview_config = config["preview"]
    capture_config = config["capture"]

    pipeline = rs.pipeline()
    rs_config = rs.config()
    serial_number = str(camera_config.get("serial_number", "")).strip()
    if serial_number:
        rs_config.enable_device(serial_number)
    rs_config.enable_stream(
        rs.stream.depth,
        int(camera_config["depth_width"]),
        int(camera_config["depth_height"]),
        rs.format.z16,
        int(camera_config["depth_fps"]),
    )
    rs_config.enable_stream(
        rs.stream.color,
        int(camera_config["color_width"]),
        int(camera_config["color_height"]),
        rs.format.bgr8,
        int(camera_config["color_fps"]),
    )

    print(f"Starting RealSense for session: {session_name}")
    profile = pipeline.start(rs_config)
    device = profile.get_device()
    depth_sensor = device.first_depth_sensor()
    depth_scale = float(depth_sensor.get_depth_scale())
    align_to_color = rs.align(rs.stream.color)

    device_metadata = {
        "name": safe_device_info(device, rs.camera_info.name),
        "serial_number": safe_device_info(
            device, rs.camera_info.serial_number
        ),
        "firmware_version": safe_device_info(
            device, rs.camera_info.firmware_version
        ),
        "usb_type": safe_device_info(
            device, rs.camera_info.usb_type_descriptor
        ),
        "depth_scale_meters_per_unit": depth_scale,
    }

    existing_stems = complete_stems(directories)
    capture_index = next_capture_index(session_name, existing_stems)
    saved_count = len(existing_stems)
    if not session_info_path.exists():
        session_info = {
            "schema_version": 1,
            "session": session_name,
            "created_at": datetime.now().astimezone().isoformat(
                timespec="seconds"
            ),
            "condition": args.condition,
            "notes": args.notes,
            "device": device_metadata,
            "capture_config": config,
        }
        atomic_write_json(session_info_path, session_info)
    else:
        existing_session = json.loads(
            session_info_path.read_text(encoding="utf-8-sig")
        )
        existing_serial = existing_session.get("device", {}).get(
            "serial_number"
        )
        if existing_serial and existing_serial != device_metadata["serial_number"]:
            pipeline.stop()
            raise RuntimeError(
                "This session was created with a different camera. "
                "Create a new session instead."
            )

    print(f"Device: {device_metadata['name']}")
    print(f"Serial: {device_metadata['serial_number']}")
    print(f"USB: {device_metadata['usb_type']}")
    print(f"Existing complete captures: {saved_count}")
    print(
        "S/Space = positive, N = negative, H = positive + Hough XYZ, "
        "A = auto on/off, Q/Esc = quit"
    )

    auto_enabled = False
    run_saved_count = 0
    last_auto_capture_time = 0.0
    pending_sample_type = "positive"
    last_saved_stem = ""
    stream_metadata: dict[str, Any] | None = None
    color_intrinsics_dict: dict[str, Any] | None = None

    try:
        for _ in range(int(capture_config["warmup_frames"])):
            pipeline.wait_for_frames()

        while True:
            frames = pipeline.wait_for_frames()
            aligned_frames = align_to_color.process(frames)
            color_frame = aligned_frames.get_color_frame()
            depth_frame = aligned_frames.get_depth_frame()
            if not color_frame or not depth_frame:
                continue

            color_image = np.asanyarray(color_frame.get_data())
            depth_image = np.asanyarray(depth_frame.get_data())
            if stream_metadata is None:
                color_intrinsics = (
                    color_frame.profile.as_video_stream_profile().get_intrinsics()
                )
                color_intrinsics_dict = intrinsics_to_dict(color_intrinsics)
                aligned_depth_intrinsics = (
                    depth_frame.profile.as_video_stream_profile().get_intrinsics()
                )
                stream_metadata = {
                    "color": {
                        "format": "BGR8",
                        "width": int(color_image.shape[1]),
                        "height": int(color_image.shape[0]),
                        "fps": int(camera_config["color_fps"]),
                        "intrinsics": color_intrinsics_dict,
                    },
                    "aligned_depth": {
                        "format": "Z16 uint16 PNG",
                        "width": int(depth_image.shape[1]),
                        "height": int(depth_image.shape[0]),
                        "fps": int(camera_config["depth_fps"]),
                        "aligned_to": "color",
                        "intrinsics": intrinsics_to_dict(
                            aligned_depth_intrinsics
                        ),
                    },
                }

            depth_visual = make_depth_visual(
                depth_image,
                depth_scale,
                float(preview_config["depth_min_m"]),
                float(preview_config["depth_max_m"]),
            )
            quality = calculate_image_quality(color_image)
            quality.update(
                calculate_depth_quality(
                    depth_image,
                    depth_scale,
                    float(preview_config["depth_min_m"]),
                    float(preview_config["depth_max_m"]),
                    int(capture_config["center_patch_radius"]),
                )
            )

            color_display = cv2.resize(
                color_image,
                (
                    int(preview_config["panel_width"]),
                    int(preview_config["panel_height"]),
                ),
                interpolation=cv2.INTER_AREA,
            )
            depth_display = cv2.resize(
                depth_visual,
                (
                    int(preview_config["panel_width"]),
                    int(preview_config["panel_height"]),
                ),
                interpolation=cv2.INTER_NEAREST,
            )
            put_status(
                color_display,
                saved_count,
                capture_index,
                pending_sample_type,
                args.condition,
                quality,
                float(capture_config["blur_warning_threshold"]),
                float(capture_config["minimum_valid_depth_ratio"]),
                auto_enabled,
            )
            cv2.putText(
                depth_display,
                "ALIGNED DEPTH PREVIEW",
                (16, int(preview_config["panel_height"]) - 20),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.7,
                (255, 255, 255),
                2,
                cv2.LINE_AA,
            )
            if last_saved_stem:
                cv2.putText(
                    depth_display,
                    f"Last: {last_saved_stem}",
                    (16, 30),
                    cv2.FONT_HERSHEY_SIMPLEX,
                    0.55,
                    (255, 255, 255),
                    2,
                    cv2.LINE_AA,
                )
            if not args.headless_captures:
                cv2.imshow(
                    "SURF_26 | RGB-D Dataset Collection",
                    np.hstack((color_display, depth_display)),
                )

            key = (
                -1
                if args.headless_captures
                else cv2.waitKey(1) & 0xFF
            )
            should_save = bool(args.headless_captures)
            should_analyze = False
            if key in (ord("s"), ord(" ")):
                pending_sample_type = "positive"
                should_save = True
            elif key == ord("n"):
                pending_sample_type = "negative"
                should_save = True
            elif key in (ord("h"), ord("H")):
                pending_sample_type = "positive"
                should_save = True
                should_analyze = True
            elif key == ord("a"):
                auto_enabled = not auto_enabled
                last_auto_capture_time = time.monotonic()
                print(f"Auto capture: {'ON' if auto_enabled else 'OFF'}")
            elif key in (ord("q"), 27):
                break

            if auto_enabled:
                now = time.monotonic()
                interval = float(
                    capture_config["auto_capture_interval_seconds"]
                )
                if now - last_auto_capture_time >= interval:
                    pending_sample_type = "positive"
                    should_save = True
                    last_auto_capture_time = now

            if should_save:
                assert stream_metadata is not None
                color_hough_analysis = None
                if should_analyze:
                    assert color_intrinsics_dict is not None
                    color_hough_analysis, hough_display = (
                        analyze_color_hough_circles(
                            color_image=color_image,
                            depth_image=depth_image,
                            depth_scale=depth_scale,
                            color_intrinsics=color_intrinsics_dict,
                            analysis_config=config["color_hough"],
                        )
                    )
                    cv2.imshow(
                        "SURF_26 | Color Hough Analysis",
                        cv2.resize(
                            hough_display,
                            (
                                int(preview_config["panel_width"]),
                                int(preview_config["panel_height"]),
                            ),
                            interpolation=cv2.INTER_AREA,
                        ),
                    )
                last_saved_stem = save_capture(
                    session_name=session_name,
                    condition=args.condition,
                    sample_type=pending_sample_type,
                    capture_index=capture_index,
                    directories=directories,
                    manifest_path=manifest_path,
                    color_image=color_image,
                    depth_image=depth_image,
                    depth_visual=depth_visual,
                    quality=quality,
                    device_metadata=device_metadata,
                    stream_metadata=stream_metadata,
                    color_frame=color_frame,
                    depth_frame=depth_frame,
                    config=config,
                    color_hough_analysis=color_hough_analysis,
                )
                print(
                    f"Saved {last_saved_stem} | {pending_sample_type} | "
                    f"sharpness={quality['sharpness_laplacian']:.1f} | "
                    f"valid_depth={quality['valid_depth_ratio'] * 100:.1f}%"
                )
                if color_hough_analysis is not None:
                    selected = color_hough_analysis["selected_circle"]
                    if selected is None:
                        print(
                            "Hough XYZ: no valid circle passed foreground "
                            "occupancy and depth checks"
                        )
                    else:
                        xyz = selected["xyz_m"]
                        center = selected["center_xy_pixels"]
                        print(
                            "Hough nearest circle | "
                            f"center=({center[0]}, {center[1]}) px | "
                            f"radius={selected['radius_pixels']} px | "
                            f"occupancy={selected['foreground_occupancy']:.3f} | "
                            f"XYZ=({xyz[0]:+.4f}, {xyz[1]:+.4f}, "
                            f"{xyz[2]:.4f}) m"
                        )
                capture_index += 1
                saved_count += 1
                run_saved_count += 1
                if (
                    args.headless_captures
                    and run_saved_count >= args.headless_captures
                ):
                    break
    finally:
        pipeline.stop()
        cv2.destroyAllWindows()

    print(f"Session complete. Total complete captures: {saved_count}")
    print(f"Output: {session_directory}")


if __name__ == "__main__":
    main()
