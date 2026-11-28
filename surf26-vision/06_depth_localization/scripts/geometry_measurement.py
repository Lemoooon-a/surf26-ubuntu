"""Geometry measurement helpers for aligned RealSense RGB-D data.

The module deliberately separates two masks:

* the full YOLO mask defines the visible footprint used for planar diameter;
* an eroded/core mask supplies depth points for robust surface estimation.

Depth along the raw silhouette is often contaminated by the background. The
diameter is therefore found by intersecting silhouette camera rays with the
locally fitted surface plane instead of trusting boundary depth samples.
"""

from __future__ import annotations

from dataclasses import dataclass
import math
from typing import Any

import cv2
import numpy as np


@dataclass(frozen=True)
class Intrinsics:
    width: int
    height: int
    fx: float
    fy: float
    ppx: float
    ppy: float

    @classmethod
    def from_dict(cls, value: dict[str, Any]) -> "Intrinsics":
        return cls(
            width=int(value["width"]),
            height=int(value["height"]),
            fx=float(value["fx"]),
            fy=float(value["fy"]),
            ppx=float(value["ppx"]),
            ppy=float(value["ppy"]),
        )


@dataclass(frozen=True)
class Plane:
    normal: np.ndarray
    offset: float
    inlier_mask: np.ndarray
    inlier_ratio: float
    rmse_m: float


def binary_mask_from_yolo(mask_data: np.ndarray, image_shape: tuple[int, int]) -> np.ndarray:
    """Resize a YOLO mask to the original image and return uint8 {0, 255}."""
    height, width = image_shape
    resized = cv2.resize(
        mask_data.astype(np.float32),
        (width, height),
        interpolation=cv2.INTER_LINEAR,
    )
    return np.where(resized >= 0.5, 255, 0).astype(np.uint8)


def mask_centroid(mask: np.ndarray) -> tuple[int, int]:
    moments = cv2.moments(mask, binaryImage=True)
    if moments["m00"] <= 0:
        ys, xs = np.nonzero(mask)
        if xs.size == 0:
            raise ValueError("Mask is empty")
        return int(np.median(xs)), int(np.median(ys))
    return (
        int(round(moments["m10"] / moments["m00"])),
        int(round(moments["m01"] / moments["m00"])),
    )


def make_inner_and_core_masks(
    mask: np.ndarray,
    erosion_ratio: float,
    minimum_erosion_pixels: int,
    maximum_erosion_pixels: int,
    core_distance_fraction: float,
) -> tuple[np.ndarray, np.ndarray, int]:
    x, y, width, height = cv2.boundingRect(mask)
    del x, y
    scale = max(1, min(width, height))
    erosion_pixels = int(round(scale * erosion_ratio))
    erosion_pixels = int(
        np.clip(
            erosion_pixels,
            minimum_erosion_pixels,
            maximum_erosion_pixels,
        )
    )
    kernel_size = erosion_pixels * 2 + 1
    kernel = cv2.getStructuringElement(
        cv2.MORPH_ELLIPSE,
        (kernel_size, kernel_size),
    )
    inner = cv2.erode(mask, kernel)
    if cv2.countNonZero(inner) < 20:
        inner = mask.copy()
        erosion_pixels = 0

    distance = cv2.distanceTransform(inner, cv2.DIST_L2, 5)
    maximum_distance = float(distance.max())
    if maximum_distance <= 0:
        core = inner.copy()
    else:
        core = np.where(
            distance >= maximum_distance * core_distance_fraction,
            255,
            0,
        ).astype(np.uint8)
    if cv2.countNonZero(core) < 20:
        core = inner.copy()
    return inner, core, erosion_pixels


def depth_statistics(values_m: np.ndarray, trim_fraction: float) -> dict[str, float]:
    values = np.asarray(values_m, dtype=np.float64)
    if values.size == 0:
        raise ValueError("No valid depth values")
    ordered = np.sort(values)
    trim_count = int(math.floor(ordered.size * trim_fraction))
    if trim_count > 0 and trim_count * 2 < ordered.size:
        trimmed = ordered[trim_count:-trim_count]
    else:
        trimmed = ordered
    return {
        "minimum_m": float(ordered[0]),
        "maximum_m": float(ordered[-1]),
        "mean_m": float(np.mean(ordered)),
        "median_m": float(np.median(ordered)),
        "trimmed_mean_m": float(np.mean(trimmed)),
        "standard_deviation_m": float(np.std(ordered)),
    }


def pixels_to_points(
    xs: np.ndarray,
    ys: np.ndarray,
    depths_m: np.ndarray,
    intrinsics: Intrinsics,
) -> np.ndarray:
    z = depths_m.astype(np.float64)
    x = (xs.astype(np.float64) - intrinsics.ppx) / intrinsics.fx * z
    y = (ys.astype(np.float64) - intrinsics.ppy) / intrinsics.fy * z
    return np.column_stack((x, y, z))


def fit_plane_ransac(
    points: np.ndarray,
    iterations: int,
    inlier_threshold_m: float,
    maximum_points: int,
    random_seed: int,
) -> Plane:
    """Fit ax+by+cz+d=0 using RANSAC and SVD refinement."""
    if points.shape[0] < 3:
        raise ValueError("At least three 3D points are required")

    rng = np.random.default_rng(random_seed)
    if points.shape[0] > maximum_points:
        sample_indices = rng.choice(points.shape[0], maximum_points, replace=False)
        fit_points = points[sample_indices]
    else:
        fit_points = points

    best_inliers: np.ndarray | None = None
    best_count = 0
    best_error = float("inf")

    for _ in range(iterations):
        sample = fit_points[rng.choice(fit_points.shape[0], 3, replace=False)]
        normal = np.cross(sample[1] - sample[0], sample[2] - sample[0])
        norm = float(np.linalg.norm(normal))
        if norm < 1e-9:
            continue
        normal /= norm
        offset = -float(np.dot(normal, sample[0]))
        distances = np.abs(fit_points @ normal + offset)
        inliers = distances <= inlier_threshold_m
        count = int(np.count_nonzero(inliers))
        error = float(np.mean(distances[inliers])) if count else float("inf")
        if count > best_count or (count == best_count and error < best_error):
            best_count = count
            best_error = error
            best_inliers = inliers

    if best_inliers is None or best_count < 3:
        raise ValueError("RANSAC could not find a valid plane")

    inlier_points = fit_points[best_inliers]
    center = np.mean(inlier_points, axis=0)
    _, _, vh = np.linalg.svd(inlier_points - center, full_matrices=False)
    normal = vh[-1]
    normal /= np.linalg.norm(normal)

    # Point the normal toward the camera origin for consistent interpretation.
    if float(np.dot(normal, center)) > 0:
        normal = -normal
    offset = -float(np.dot(normal, center))

    all_distances = np.abs(points @ normal + offset)
    all_inliers = all_distances <= inlier_threshold_m
    inlier_ratio = float(np.mean(all_inliers))
    if np.any(all_inliers):
        rmse = float(np.sqrt(np.mean(np.square(all_distances[all_inliers]))))
    else:
        rmse = float("inf")
    return Plane(
        normal=normal,
        offset=offset,
        inlier_mask=all_inliers,
        inlier_ratio=inlier_ratio,
        rmse_m=rmse,
    )


def intersect_pixel_ray_with_plane(
    pixel: tuple[float, float],
    intrinsics: Intrinsics,
    plane: Plane,
) -> np.ndarray:
    u, v = pixel
    ray = np.array(
        [
            (u - intrinsics.ppx) / intrinsics.fx,
            (v - intrinsics.ppy) / intrinsics.fy,
            1.0,
        ],
        dtype=np.float64,
    )
    denominator = float(np.dot(plane.normal, ray))
    if abs(denominator) < 1e-9:
        raise ValueError("Pixel ray is parallel to the fitted plane")
    scale = -plane.offset / denominator
    if scale <= 0:
        raise ValueError("Plane intersection lies behind the camera")
    return ray * scale


def plane_basis(normal: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    reference = np.array([0.0, 0.0, 1.0])
    if abs(float(np.dot(reference, normal))) > 0.9:
        reference = np.array([1.0, 0.0, 0.0])
    axis_u = np.cross(normal, reference)
    axis_u /= np.linalg.norm(axis_u)
    axis_v = np.cross(normal, axis_u)
    axis_v /= np.linalg.norm(axis_v)
    return axis_u, axis_v


def longest_planar_diameter(
    mask: np.ndarray,
    intrinsics: Intrinsics,
    plane: Plane,
    maximum_contour_points: int,
) -> dict[str, Any]:
    contours, _ = cv2.findContours(
        mask,
        cv2.RETR_EXTERNAL,
        cv2.CHAIN_APPROX_NONE,
    )
    if not contours:
        raise ValueError("Mask has no contour")
    contour = max(contours, key=cv2.contourArea).reshape(-1, 2)
    if contour.shape[0] < 2:
        raise ValueError("Mask contour has fewer than two points")

    if contour.shape[0] > maximum_contour_points:
        indices = np.linspace(
            0,
            contour.shape[0] - 1,
            maximum_contour_points,
            dtype=np.int32,
        )
        contour = contour[indices]

    points_3d: list[np.ndarray] = []
    pixels: list[tuple[int, int]] = []
    for pixel in contour:
        point = intersect_pixel_ray_with_plane(
            (float(pixel[0]), float(pixel[1])),
            intrinsics,
            plane,
        )
        points_3d.append(point)
        pixels.append((int(pixel[0]), int(pixel[1])))

    xyz = np.asarray(points_3d)
    axis_u, axis_v = plane_basis(plane.normal)
    origin = np.mean(xyz, axis=0)
    relative = xyz - origin
    planar = np.column_stack((relative @ axis_u, relative @ axis_v))

    hull_indices = cv2.convexHull(
        planar.astype(np.float32),
        returnPoints=False,
    ).reshape(-1)
    hull_planar = planar[hull_indices]
    hull_xyz = xyz[hull_indices]
    hull_pixels = [pixels[int(index)] for index in hull_indices]
    if hull_planar.shape[0] < 2:
        raise ValueError("Projected contour hull has fewer than two points")

    maximum_squared = -1.0
    endpoint_indices = (0, 1)
    # A contour contains at most a few hundred points after sampling. Chunking
    # avoids a large HxHx3 temporary array.
    for index in range(hull_planar.shape[0]):
        delta = hull_planar[index + 1 :] - hull_planar[index]
        if delta.size == 0:
            continue
        squared = np.einsum("ij,ij->i", delta, delta)
        local = int(np.argmax(squared))
        value = float(squared[local])
        if value > maximum_squared:
            maximum_squared = value
            endpoint_indices = (index, index + 1 + local)

    first, second = endpoint_indices
    return {
        "diameter_m": float(math.sqrt(maximum_squared)),
        "endpoint_pixels": [
            [int(hull_pixels[first][0]), int(hull_pixels[first][1])],
            [int(hull_pixels[second][0]), int(hull_pixels[second][1])],
        ],
        "endpoint_xyz_m": [
            [float(value) for value in hull_xyz[first]],
            [float(value) for value in hull_xyz[second]],
        ],
        "method": "mask contour rays intersected with fitted local plane",
    }


def measure_instance(
    mask: np.ndarray,
    depth_raw: np.ndarray,
    depth_scale: float,
    intrinsics: Intrinsics,
    config: dict[str, Any],
) -> tuple[dict[str, Any], dict[str, Any]]:
    """Measure one instance and return JSON-ready data plus drawing helpers."""
    depth_config = config["depth"]
    mask_config = config["mask"]
    plane_config = config["plane"]
    diameter_config = config["diameter"]

    inner, core, erosion_pixels = make_inner_and_core_masks(
        mask=mask,
        erosion_ratio=float(mask_config["erosion_ratio"]),
        minimum_erosion_pixels=int(mask_config["minimum_erosion_pixels"]),
        maximum_erosion_pixels=int(mask_config["maximum_erosion_pixels"]),
        core_distance_fraction=float(mask_config["core_distance_fraction"]),
    )

    depth_m = depth_raw.astype(np.float64) * depth_scale
    globally_valid = (
        (depth_raw > 0)
        & (depth_m >= float(depth_config["minimum_m"]))
        & (depth_m <= float(depth_config["maximum_m"]))
    )
    inner_area = int(cv2.countNonZero(inner))
    valid_inner = (inner > 0) & globally_valid
    valid_count = int(np.count_nonzero(valid_inner))
    valid_ratio = valid_count / inner_area if inner_area else 0.0

    base = {
        "status": "OK",
        "mask_area_pixels": int(cv2.countNonZero(mask)),
        "inner_mask_area_pixels": inner_area,
        "erosion_pixels": erosion_pixels,
        "valid_depth_pixels": valid_count,
        "valid_depth_ratio": valid_ratio,
    }

    minimum_valid_pixels = int(depth_config["minimum_valid_pixels"])
    if valid_count < minimum_valid_pixels:
        base["status"] = "INSUFFICIENT_VALID_DEPTH"
        base["message"] = (
            f"Only {valid_count} valid pixels; at least "
            f"{minimum_valid_pixels} are required"
        )
        return base, {"mask": mask, "inner": inner, "core": core}

    values_m = depth_m[valid_inner]
    base["depth_statistics"] = depth_statistics(
        values_m,
        float(depth_config["trim_fraction"]),
    )

    valid_core = (core > 0) & globally_valid
    core_ys, core_xs = np.nonzero(valid_core)
    if core_xs.size < minimum_valid_pixels:
        core_ys, core_xs = np.nonzero(valid_inner)
        valid_core = valid_inner

    core_depths = depth_m[core_ys, core_xs]
    core_points = pixels_to_points(
        core_xs,
        core_ys,
        core_depths,
        intrinsics,
    )
    try:
        plane = fit_plane_ransac(
            points=core_points,
            iterations=int(plane_config["ransac_iterations"]),
            inlier_threshold_m=float(plane_config["inlier_threshold_m"]),
            maximum_points=int(plane_config["maximum_points"]),
            random_seed=int(plane_config["random_seed"]),
        )
    except ValueError as error:
        base["status"] = "PLANE_FIT_FAILED"
        base["message"] = str(error)
        return base, {"mask": mask, "inner": inner, "core": core}

    center_x, center_y = mask_centroid(core)
    try:
        surface_point = intersect_pixel_ray_with_plane(
            (center_x, center_y),
            intrinsics,
            plane,
        )
        diameter = longest_planar_diameter(
            mask=mask,
            intrinsics=intrinsics,
            plane=plane,
            maximum_contour_points=int(
                diameter_config["maximum_contour_points"]
            ),
        )
    except ValueError as error:
        base["status"] = "GEOMETRY_FAILED"
        base["message"] = str(error)
        return base, {
            "mask": mask,
            "inner": inner,
            "core": core,
            "plane": plane,
        }

    base["surface"] = {
        "representative_pixel": [center_x, center_y],
        "center_xyz_m": [float(value) for value in surface_point],
        "center_distance_m": float(np.linalg.norm(surface_point)),
        "center_z_m": float(surface_point[2]),
        "plane_normal_toward_camera": [
            float(value) for value in plane.normal
        ],
        "plane_distance_from_camera_m": abs(float(plane.offset)),
        "plane_inlier_ratio": plane.inlier_ratio,
        "plane_rmse_m": plane.rmse_m,
    }
    base["diameter"] = diameter

    warnings: list[str] = []
    if valid_ratio < float(depth_config["minimum_valid_ratio"]):
        warnings.append("LOW_VALID_DEPTH_RATIO")
    if plane.inlier_ratio < float(plane_config["minimum_inlier_ratio"]):
        warnings.append("LOW_PLANE_INLIER_RATIO")
    if plane.rmse_m > float(plane_config["maximum_rmse_m"]):
        warnings.append("HIGH_PLANE_RMSE")
    if warnings:
        base["status"] = "LOW_CONFIDENCE"
        base["warnings"] = warnings

    helpers = {
        "mask": mask,
        "inner": inner,
        "core": core,
        "plane": plane,
        "center_pixel": (center_x, center_y),
        "diameter_pixels": diameter["endpoint_pixels"],
    }
    return base, helpers


def colorize_depth(
    depth_raw: np.ndarray,
    depth_scale: float,
    minimum_m: float,
    maximum_m: float,
) -> np.ndarray:
    depth_m = depth_raw.astype(np.float32) * depth_scale
    valid = (
        (depth_raw > 0)
        & (depth_m >= minimum_m)
        & (depth_m <= maximum_m)
    )
    normalized = np.zeros(depth_raw.shape, dtype=np.uint8)
    clipped = np.clip(depth_m, minimum_m, maximum_m)
    normalized[valid] = (
        (maximum_m - clipped[valid])
        / (maximum_m - minimum_m)
        * 255.0
    ).astype(np.uint8)
    visual = cv2.applyColorMap(normalized, cv2.COLORMAP_TURBO)
    visual[~valid] = (0, 0, 0)
    return visual
