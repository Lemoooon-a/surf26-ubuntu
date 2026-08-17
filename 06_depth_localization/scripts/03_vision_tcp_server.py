#!/usr/bin/env python3
"""Vision Gateway Protocol v1 server backed by RealSense and YOLO.

The model and camera are initialized once at server startup. Each TCP
connection accepts exactly one newline-terminated ``capture_request``, captures
and processes one aligned RGB-D frame, sends exactly one response, and closes
the connection.
"""

from __future__ import annotations

import argparse
from dataclasses import dataclass
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import logging
import math
from pathlib import Path
import socket
import sys
import threading
import time
from typing import Any, Protocol
from urllib.parse import urlsplit


PROTOCOL_VERSION = 1
CAMERA_FRAME = "camera_color_optical_frame"
MAXIMUM_MESSAGE_BYTES = 65536
CAPTURE_REQUEST_FIELDS = {
    "protocol_version",
    "type",
    "request_id",
    "camera_frame",
    "timestamp",
}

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
PREVIEW_WINDOW_NAME = "SURF_26 Vision TCP Server"
PREVIEW_WIDTH = 960
PREVIEW_HEIGHT = 540
MJPEG_BOUNDARY = "frame"
DEFAULT_STREAM_HOST = "127.0.0.1"
DEFAULT_STREAM_PORT = 9100
DEFAULT_STREAM_JPEG_QUALITY = 80
DEFAULT_MINIMUM_DIAMETER_MM = 42.0
DEFAULT_NORMAL_MAXIMUM_DIAMETER_MM = 52.0

LOGGER = logging.getLogger("vision_tcp_server")


class ProtocolError(ValueError):
    """The received request does not satisfy Vision Gateway Protocol v1."""


class CameraCaptureError(RuntimeError):
    """A RealSense frame could not be acquired."""


class VisionInferenceError(RuntimeError):
    """Model inference or geometry measurement failed."""


class MJPEGFrameBuffer:
    """Thread-safe latest-frame cache shared by inference and HTTP clients."""

    def __init__(self) -> None:
        self._condition = threading.Condition()
        self._jpeg: bytes | None = None
        self._sequence = 0
        self._clients = 0
        self._closed = False

    @property
    def has_clients(self) -> bool:
        with self._condition:
            return self._clients > 0 and not self._closed

    @property
    def ready(self) -> bool:
        with self._condition:
            return self._jpeg is not None and not self._closed

    @property
    def client_count(self) -> int:
        with self._condition:
            return self._clients

    def add_client(self) -> None:
        with self._condition:
            if self._closed:
                raise RuntimeError("MJPEG frame buffer is closed")
            self._clients += 1
            self._condition.notify_all()

    def remove_client(self) -> None:
        with self._condition:
            self._clients = max(0, self._clients - 1)

    def publish(self, jpeg: bytes) -> None:
        if not jpeg:
            raise ValueError("JPEG frame must not be empty")
        with self._condition:
            if self._closed:
                return
            self._jpeg = bytes(jpeg)
            self._sequence += 1
            self._condition.notify_all()

    def wait_for_frame(
        self,
        after_sequence: int,
        timeout_seconds: float,
    ) -> tuple[int, bytes | None, bool]:
        deadline = time.monotonic() + timeout_seconds
        with self._condition:
            while self._sequence <= after_sequence and not self._closed:
                remaining = deadline - time.monotonic()
                if remaining <= 0.0:
                    break
                self._condition.wait(remaining)
            if self._closed:
                return self._sequence, None, True
            if self._sequence <= after_sequence or self._jpeg is None:
                return self._sequence, None, False
            return self._sequence, self._jpeg, False

    def close(self) -> None:
        with self._condition:
            self._closed = True
            self._condition.notify_all()


@dataclass(frozen=True)
class TargetDetection:
    timestamp: float
    target_id: str | None
    confidence: float | None
    x_mm: float
    y_mm: float
    z_mm: float
    size_class: str
    source_instance_id: int | None = None
    diameter_mm: float | None = None

    def __post_init__(self) -> None:
        if self.size_class not in {"normal", "oversized"}:
            raise ValueError(
                "TargetDetection.size_class must be 'normal' or 'oversized'"
            )


@dataclass(frozen=True)
class CaptureOutcome:
    detection: TargetDetection | None
    reason: str | None = None

    def __post_init__(self) -> None:
        if (self.detection is None) == (self.reason is None):
            raise ValueError(
                "CaptureOutcome must contain either a detection or a reason"
            )


class VisionBackend(Protocol):
    def start(self) -> None:
        """Initialize model and camera resources."""

    def capture(self) -> CaptureOutcome:
        """Capture one frame and return at most one valid target."""

    def close(self) -> None:
        """Release model and camera resources."""


class RealSenseVisionBackend:
    """Existing SURF_26 segmentation and depth-localization inference path."""

    def __init__(
        self,
        *,
        weights_path: Path,
        geometry_config_path: Path,
        imgsz: int,
        confidence: float,
        compute_device: str,
        camera_serial: str,
        warmup_frames: int,
        frame_timeout_seconds: float,
        display: bool,
        log_detections: bool,
        minimum_diameter_mm: float | None = None,
        normal_maximum_diameter_mm: float = DEFAULT_NORMAL_MAXIMUM_DIAMETER_MM,
        stream_buffer: MJPEGFrameBuffer | None = None,
        stream_jpeg_quality: int = DEFAULT_STREAM_JPEG_QUALITY,
    ) -> None:
        self.weights_path = weights_path.resolve()
        self.geometry_config_path = geometry_config_path.resolve()
        self.imgsz = imgsz
        self.confidence = confidence
        self.compute_device = compute_device
        self.camera_serial = camera_serial
        self.warmup_frames = warmup_frames
        self.frame_timeout_ms = max(1, round(frame_timeout_seconds * 1000.0))
        self.display = display
        self.log_detections = log_detections
        self.minimum_diameter_mm = minimum_diameter_mm
        self.normal_maximum_diameter_mm = normal_maximum_diameter_mm
        self.stream_buffer = stream_buffer
        self.stream_jpeg_quality = stream_jpeg_quality

        self._model: Any = None
        self._pipeline: Any = None
        self._align: Any = None
        self._depth_scale: float | None = None
        self._geometry_config: dict[str, Any] | None = None
        self._numpy: Any = None
        self._rs: Any = None
        self._intrinsics_type: Any = None
        self._binary_mask_from_yolo: Any = None
        self._measure_instance: Any = None
        self._device: str | int | None = None
        self._cv2: Any = None
        self._window_created = False
        self._last_preview_error_log = 0.0
        self._last_stream_error_log = 0.0

    def start(self) -> None:
        if self._pipeline is not None:
            return
        if not self.weights_path.is_file():
            raise FileNotFoundError(f"Model not found: {self.weights_path}")
        if not self.geometry_config_path.is_file():
            raise FileNotFoundError(
                f"Geometry config not found: {self.geometry_config_path}"
            )

        try:
            import cv2
            import numpy as np
            import pyrealsense2 as rs
            import torch
            from ultralytics import YOLO

            from geometry_measurement import (
                Intrinsics,
                binary_mask_from_yolo,
                measure_instance,
            )
        except ImportError as exc:
            raise RuntimeError(
                "Vision dependencies are missing; run this server in the "
                "SURF_26 vision environment"
            ) from exc

        devices = list(rs.context().query_devices())
        if not devices:
            raise CameraCaptureError("no RealSense device is connected")
        if self.camera_serial:
            serials = {
                device.get_info(rs.camera_info.serial_number)
                for device in devices
            }
            if self.camera_serial not in serials:
                raise CameraCaptureError(
                    f"RealSense serial {self.camera_serial!r} is not connected"
                )

        geometry_config = json.loads(
            self.geometry_config_path.read_text(encoding="utf-8")
        )
        device: str | int
        if self.compute_device == "auto":
            device = 0 if torch.cuda.is_available() else "cpu"
        else:
            device = (
                int(self.compute_device)
                if self.compute_device.isdigit()
                else self.compute_device
            )

        LOGGER.info("Loading model: %s", self.weights_path)
        LOGGER.info("Compute device: %s", device)
        model = YOLO(str(self.weights_path))
        if model.task != "segment":
            raise ValueError(
                f"Expected segmentation weights, got model task {model.task!r}"
            )

        pipeline = rs.pipeline()
        camera_config = rs.config()
        if self.camera_serial:
            camera_config.enable_device(self.camera_serial)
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

        try:
            profile = pipeline.start(camera_config)
            depth_scale = float(
                profile.get_device().first_depth_sensor().get_depth_scale()
            )
            align = rs.align(rs.stream.color)
            for _ in range(self.warmup_frames):
                pipeline.wait_for_frames(self.frame_timeout_ms)
        except Exception as exc:
            try:
                pipeline.stop()
            except Exception:
                pass
            raise CameraCaptureError(
                f"failed to start or warm up RealSense: {exc}"
            ) from exc

        camera = profile.get_device()
        LOGGER.info(
            "Camera: %s (serial %s), depth scale %.9f m/unit",
            camera.get_info(rs.camera_info.name),
            camera.get_info(rs.camera_info.serial_number),
            depth_scale,
        )

        self._model = model
        self._pipeline = pipeline
        self._align = align
        self._depth_scale = depth_scale
        self._geometry_config = geometry_config
        self._numpy = np
        self._rs = rs
        self._intrinsics_type = Intrinsics
        self._binary_mask_from_yolo = binary_mask_from_yolo
        self._measure_instance = measure_instance
        self._device = device
        self._cv2 = cv2
        if self.display:
            LOGGER.info(
                "Continuous preview enabled; TCP requests remain available "
                "between frames"
            )
        if self.stream_buffer is not None:
            LOGGER.info(
                "MJPEG frame publishing enabled; inference runs while web "
                "clients are connected"
            )
        minimum_label = (
            f"{self.minimum_diameter_mm:.1f}"
            if self.minimum_diameter_mm is not None
            else "disabled"
        )
        LOGGER.info(
            "Target size policy: minimum=%s mm, normal_maximum=%.1f mm; "
            "larger targets are returned as oversized",
            minimum_label,
            self.normal_maximum_diameter_mm,
        )

    def capture(self) -> CaptureOutcome:
        outcome, color_image, depth_image, instances, frame_number = (
            self._capture_frame()
        )
        if self.log_detections:
            self._log_outcome(outcome, frame_number)
        self._publish_stream_frame(
            color_image=color_image,
            depth_image=depth_image,
            instances=instances,
            outcome=outcome,
        )
        if self.display:
            try:
                self._show_preview(color_image, instances, outcome)
            except Exception as exc:
                LOGGER.warning("Preview failed and has been disabled: %s", exc)
                self.display = False
        return outcome

    def service_idle(self) -> None:
        """Continuously refresh local inference while no client is pending."""
        stream_requested = (
            self.stream_buffer is not None and self.stream_buffer.has_clients
        )
        if not self.display and not stream_requested:
            return
        try:
            outcome, color_image, depth_image, instances, _ = self._capture_frame()
        except (CameraCaptureError, VisionInferenceError) as exc:
            now = time.monotonic()
            if now - self._last_preview_error_log >= 2.0:
                LOGGER.warning("Continuous preview frame failed: %s", exc)
                self._last_preview_error_log = now
            self.poll_display_events()
            return
        if stream_requested:
            self._publish_stream_frame(
                color_image=color_image,
                depth_image=depth_image,
                instances=instances,
                outcome=outcome,
            )
        if not self.display:
            return
        try:
            self._show_preview(color_image, instances, outcome)
        except Exception as exc:
            LOGGER.warning("Preview failed and has been disabled: %s", exc)
            self.display = False

    def _capture_frame(
        self,
    ) -> tuple[CaptureOutcome, Any, Any, list[dict[str, Any]], int]:
        if self._pipeline is None:
            raise RuntimeError("Vision backend has not been started")

        try:
            frames = self._pipeline.wait_for_frames(self.frame_timeout_ms)
            aligned = self._align.process(frames)
            color_frame = aligned.get_color_frame()
            depth_frame = aligned.get_depth_frame()
            if not color_frame or not depth_frame:
                raise RuntimeError("aligned color or depth frame is missing")
            capture_timestamp = time.time()
            color_image = self._numpy.asanyarray(color_frame.get_data())
            depth_image = self._numpy.asanyarray(depth_frame.get_data())
            if depth_image.ndim == 3 and depth_image.shape[2] == 1:
                depth_image = depth_image[:, :, 0]
            raw_intrinsics = (
                color_frame.profile.as_video_stream_profile().get_intrinsics()
            )
            intrinsics = self._intrinsics_type(
                width=int(raw_intrinsics.width),
                height=int(raw_intrinsics.height),
                fx=float(raw_intrinsics.fx),
                fy=float(raw_intrinsics.fy),
                ppx=float(raw_intrinsics.ppx),
                ppy=float(raw_intrinsics.ppy),
            )
            frame_number = int(color_frame.get_frame_number())
        except Exception as exc:
            raise CameraCaptureError(f"camera frame acquisition failed: {exc}") from exc

        try:
            result = self._model.predict(
                source=color_image,
                imgsz=self.imgsz,
                conf=self.confidence,
                device=self._device,
                verbose=False,
            )[0]
            instances = self._measure_result(
                result=result,
                depth_image=depth_image,
                intrinsics=intrinsics,
            )
        except VisionInferenceError:
            raise
        except Exception as exc:
            raise VisionInferenceError(
                f"model inference or geometry measurement failed: {exc}"
            ) from exc

        outcome = select_capture_outcome(
            instances=instances,
            capture_timestamp=capture_timestamp,
            frame_number=frame_number,
            minimum_diameter_mm=self.minimum_diameter_mm,
            normal_maximum_diameter_mm=self.normal_maximum_diameter_mm,
        )
        return outcome, color_image, depth_image, instances, frame_number

    def _measure_result(
        self,
        *,
        result: Any,
        depth_image: Any,
        intrinsics: Any,
    ) -> list[dict[str, Any]]:
        boxes = result.boxes
        masks_result = result.masks
        if boxes is None or len(boxes) == 0:
            return []
        if masks_result is None:
            raise VisionInferenceError(
                "segmentation model returned boxes without instance masks"
            )

        masks = masks_result.data.detach().cpu().numpy()
        classes = boxes.cls.detach().cpu().numpy().astype(int)
        confidences = boxes.conf.detach().cpu().numpy()
        if not (len(masks) == len(classes) == len(confidences)):
            raise VisionInferenceError("model result arrays have inconsistent lengths")

        instances: list[dict[str, Any]] = []
        for index, mask_data in enumerate(masks):
            mask = self._binary_mask_from_yolo(mask_data, depth_image.shape)
            measurement, helpers = self._measure_instance(
                mask=mask,
                depth_raw=depth_image,
                depth_scale=self._depth_scale,
                intrinsics=intrinsics,
                config=self._geometry_config,
            )
            class_id = int(classes[index])
            instances.append(
                {
                    "instance_id": index + 1,
                    "class_id": class_id,
                    "class_name": str(self._model.names[class_id]),
                    "confidence": float(confidences[index]),
                    "measurement": measurement,
                    "_mask": mask,
                    "_helpers": helpers,
                }
            )
        return instances

    def _log_outcome(self, outcome: CaptureOutcome, frame_number: int) -> None:
        detection = outcome.detection
        if detection is None:
            LOGGER.info(
                "Detection frame=%s result=no_target reason=%s",
                frame_number,
                outcome.reason,
            )
            return
        confidence = (
            f"{detection.confidence:.3f}"
            if detection.confidence is not None
            else "null"
        )
        diameter = (
            f"{detection.diameter_mm:.1f}"
            if detection.diameter_mm is not None
            else "null"
        )
        LOGGER.info(
            "Detection frame=%s instance=%s confidence=%s diameter_mm=%s "
            "size_class=%s "
            "position_mm=(x=%.1f, y=%.1f, z=%.1f)",
            frame_number,
            detection.source_instance_id,
            confidence,
            diameter,
            detection.size_class,
            detection.x_mm,
            detection.y_mm,
            detection.z_mm,
        )

    def _show_preview(
        self,
        color_image: Any,
        instances: list[dict[str, Any]],
        outcome: CaptureOutcome,
    ) -> None:
        preview = self._render_annotated_preview(
            color_image=color_image,
            instances=instances,
            outcome=outcome,
        )
        self._cv2.imshow(PREVIEW_WINDOW_NAME, preview)
        self._window_created = True
        self.poll_display_events()

    def _render_annotated_preview(
        self,
        *,
        color_image: Any,
        instances: list[dict[str, Any]],
        outcome: CaptureOutcome,
    ) -> Any:
        cv2 = self._cv2
        annotated = color_image.copy()
        selected_id = (
            outcome.detection.source_instance_id
            if outcome.detection is not None
            else None
        )

        for instance in instances:
            mask = instance.get("_mask")
            if mask is None:
                continue
            measurement = instance["measurement"]
            status = str(measurement.get("status", "UNKNOWN"))
            instance_id = int(instance["instance_id"])
            selected = selected_id == instance_id
            diameter_mm = measurement_diameter_mm(measurement)
            diameter_state = classify_diameter_mm(
                diameter_mm,
                self.minimum_diameter_mm,
                self.normal_maximum_diameter_mm,
            )
            if selected:
                color = (0, 255, 0)
            elif diameter_state == "below_minimum":
                color = (0, 80, 255)
            elif diameter_state == "oversized":
                color = (255, 80, 220)
            elif status == "OK":
                color = (0, 200, 255)
            else:
                color = (0, 140, 255)

            overlay = annotated.copy()
            overlay[mask > 0] = color
            cv2.addWeighted(overlay, 0.25, annotated, 0.75, 0, dst=annotated)
            contours, _ = cv2.findContours(
                mask,
                cv2.RETR_EXTERNAL,
                cv2.CHAIN_APPROX_SIMPLE,
            )
            cv2.drawContours(annotated, contours, -1, color, 2, cv2.LINE_AA)

            x, y, _, _ = cv2.boundingRect(mask)
            confidence = float(instance["confidence"])
            first_line = (
                f"#{instance_id} {instance['class_name']} "
                f"conf={confidence:.2f} {status}"
            )
            lines = [first_line]
            if diameter_mm is not None:
                diameter_line = (
                    f"D={diameter_mm:.1f} mm {diameter_state.upper()}"
                )
                lines.append(diameter_line)
            surface = measurement.get("surface")
            if status == "OK" and isinstance(surface, dict):
                xyz = surface.get("center_xyz_m")
                if isinstance(xyz, (list, tuple)) and len(xyz) == 3:
                    lines.append(
                        "XYZ=(%+.1f, %+.1f, %.1f) mm"
                        % (
                            float(xyz[0]) * 1000.0,
                            float(xyz[1]) * 1000.0,
                            float(xyz[2]) * 1000.0,
                        )
                    )

            helpers = instance.get("_helpers")
            if isinstance(helpers, dict) and status == "OK":
                center = helpers.get("center_pixel")
                if center is not None:
                    center_point = tuple(int(value) for value in center)
                    cv2.circle(
                        annotated,
                        center_point,
                        7,
                        (0, 0, 255),
                        -1,
                        cv2.LINE_AA,
                    )
                diameter = helpers.get("diameter_pixels")
                if diameter is not None and len(diameter) == 2:
                    first = tuple(int(value) for value in diameter[0])
                    second = tuple(int(value) for value in diameter[1])
                    cv2.line(
                        annotated,
                        first,
                        second,
                        (255, 255, 0),
                        3,
                        cv2.LINE_AA,
                    )

            text_y = max(30, y - 12)
            for line_index, line in enumerate(lines):
                position = (max(8, x), text_y + line_index * 25)
                cv2.putText(
                    annotated,
                    line,
                    position,
                    cv2.FONT_HERSHEY_SIMPLEX,
                    0.62,
                    (0, 0, 0),
                    4,
                    cv2.LINE_AA,
                )
                cv2.putText(
                    annotated,
                    line,
                    position,
                    cv2.FONT_HERSHEY_SIMPLEX,
                    0.62,
                    (255, 255, 255),
                    2,
                    cv2.LINE_AA,
                )

        if outcome.detection is None:
            summary = f"NO TARGET: {outcome.reason}"
            summary_color = (0, 255, 255)
        else:
            detection = outcome.detection
            summary = (
                f"SELECTED XYZ=({detection.x_mm:+.1f}, "
                f"{detection.y_mm:+.1f}, {detection.z_mm:.1f}) mm"
            )
            if detection.diameter_mm is not None:
                summary += f" D={detection.diameter_mm:.1f} mm"
            summary += f" {detection.size_class.upper()}"
            summary_color = (0, 255, 0)
        cv2.putText(
            annotated,
            summary,
            (20, 40),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.8,
            (0, 0, 0),
            5,
            cv2.LINE_AA,
        )
        cv2.putText(
            annotated,
            summary,
            (20, 40),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.8,
            summary_color,
            2,
            cv2.LINE_AA,
        )
        return cv2.resize(
            annotated,
            (PREVIEW_WIDTH, PREVIEW_HEIGHT),
            interpolation=cv2.INTER_AREA,
        )

    def _publish_stream_frame(
        self,
        *,
        color_image: Any,
        depth_image: Any,
        instances: list[dict[str, Any]],
        outcome: CaptureOutcome,
    ) -> None:
        if self.stream_buffer is None:
            return
        try:
            color_preview = self._render_annotated_preview(
                color_image=color_image,
                instances=instances,
                outcome=outcome,
            )
            depth_preview = self._render_depth_preview(depth_image)
            composite = self._numpy.vstack((color_preview, depth_preview))
            encoded, jpeg = self._cv2.imencode(
                ".jpg",
                composite,
                [self._cv2.IMWRITE_JPEG_QUALITY, self.stream_jpeg_quality],
            )
            if not encoded:
                raise RuntimeError("OpenCV could not encode the MJPEG frame")
            self.stream_buffer.publish(jpeg.tobytes())
        except Exception as exc:
            now = time.monotonic()
            if now - self._last_stream_error_log >= 2.0:
                LOGGER.warning("MJPEG frame generation failed: %s", exc)
                self._last_stream_error_log = now

    def _render_depth_preview(self, depth_image: Any) -> Any:
        minimum_m = float(
            self._geometry_config.get("depth", {}).get("minimum_m", 0.15)
        )
        maximum_m = float(
            self._geometry_config.get("depth", {}).get("maximum_m", 1.5)
        )
        depth_m = depth_image.astype(self._numpy.float32) * self._depth_scale
        valid = (
            self._numpy.isfinite(depth_m)
            & (depth_m >= minimum_m)
            & (depth_m <= maximum_m)
        )
        span_m = max(maximum_m - minimum_m, 1e-6)
        normalized = self._numpy.clip(
            (maximum_m - depth_m) / span_m,
            0.0,
            1.0,
        )
        depth_u8 = (normalized * 255.0).astype(self._numpy.uint8)
        depth_u8[~valid] = 0
        depth_color = self._cv2.applyColorMap(
            depth_u8,
            self._cv2.COLORMAP_TURBO,
        )
        depth_color[~valid] = 0
        label = f"ALIGNED DEPTH {minimum_m:.2f}-{maximum_m:.2f} m"
        self._cv2.putText(
            depth_color,
            label,
            (20, 40),
            self._cv2.FONT_HERSHEY_SIMPLEX,
            0.8,
            (0, 0, 0),
            5,
            self._cv2.LINE_AA,
        )
        self._cv2.putText(
            depth_color,
            label,
            (20, 40),
            self._cv2.FONT_HERSHEY_SIMPLEX,
            0.8,
            (255, 255, 255),
            2,
            self._cv2.LINE_AA,
        )
        return self._cv2.resize(
            depth_color,
            (PREVIEW_WIDTH, PREVIEW_HEIGHT),
            interpolation=self._cv2.INTER_NEAREST,
        )

    def poll_display_events(self) -> None:
        if not self.display or not self._window_created or self._cv2 is None:
            return
        key = self._cv2.waitKey(1) & 0xFF
        if key in (ord("q"), 27):
            self._cv2.destroyWindow(PREVIEW_WINDOW_NAME)
            self._window_created = False
            self.display = False
            LOGGER.info("Preview window closed; TCP service remains active")

    def close(self) -> None:
        if self._window_created and self._cv2 is not None:
            try:
                self._cv2.destroyWindow(PREVIEW_WINDOW_NAME)
            except Exception:
                pass
            self._window_created = False
        pipeline = self._pipeline
        self._pipeline = None
        if pipeline is not None:
            try:
                pipeline.stop()
            except Exception as exc:
                LOGGER.warning("Failed to stop RealSense cleanly: %s", exc)


def select_capture_outcome(
    *,
    instances: list[dict[str, Any]],
    capture_timestamp: float,
    frame_number: int,
    minimum_diameter_mm: float | None = DEFAULT_MINIMUM_DIAMETER_MM,
    normal_maximum_diameter_mm: float = DEFAULT_NORMAL_MAXIMUM_DIAMETER_MM,
) -> CaptureOutcome:
    """Select a protocol-compliant target from normal and oversized candidates."""
    if not instances:
        return CaptureOutcome(detection=None, reason="no_mushroom_detected")

    validate_size_thresholds(
        minimum_diameter_mm,
        normal_maximum_diameter_mm,
    )
    candidates: list[TargetDetection] = []
    valid_geometry_found = False
    below_minimum_found = False
    for instance in instances:
        measurement = instance.get("measurement")
        if not isinstance(measurement, dict) or measurement.get("status") != "OK":
            continue
        surface = measurement.get("surface")
        if not isinstance(surface, dict):
            continue
        xyz = surface.get("center_xyz_m")
        if not isinstance(xyz, (list, tuple)) or len(xyz) != 3:
            continue
        if not all(_is_finite_number(value) for value in xyz):
            continue
        x_m, y_m, z_m = (float(value) for value in xyz)
        if z_m <= 0.0:
            continue
        valid_geometry_found = True

        diameter_mm = measurement_diameter_mm(measurement)
        diameter_state = classify_diameter_mm(
            diameter_mm,
            minimum_diameter_mm,
            normal_maximum_diameter_mm,
        )
        if diameter_state == "below_minimum":
            below_minimum_found = True
            continue
        if diameter_state == "unavailable":
            continue

        confidence_value = instance.get("confidence")
        confidence = (
            float(confidence_value)
            if _is_finite_number(confidence_value)
            and 0.0 <= float(confidence_value) <= 1.0
            else None
        )
        candidates.append(
            TargetDetection(
                timestamp=float(capture_timestamp),
                # The existing live pipeline has no stable cross-frame tracker.
                target_id=None,
                confidence=confidence,
                x_mm=x_m * 1000.0,
                y_mm=y_m * 1000.0,
                z_mm=z_m * 1000.0,
                size_class=diameter_state,
                diameter_mm=diameter_mm,
                source_instance_id=(
                    int(instance["instance_id"])
                    if _is_finite_number(instance.get("instance_id"))
                    else None
                ),
            )
        )

    if not candidates:
        if below_minimum_found:
            return CaptureOutcome(
                detection=None,
                reason="below_minimum_size",
            )
        if valid_geometry_found:
            return CaptureOutcome(
                detection=None,
                reason="no_target_with_valid_diameter",
            )
        return CaptureOutcome(
            detection=None,
            reason="no_target_with_valid_geometry",
        )

    # Prefer confidence; for equal confidence, prefer the nearer target.
    selected = max(
        candidates,
        key=lambda item: (
            item.confidence if item.confidence is not None else -1.0,
            -item.z_mm,
        ),
    )
    LOGGER.debug("Selected target from RealSense frame %s", frame_number)
    return CaptureOutcome(detection=selected)


def validate_size_thresholds(
    minimum_diameter_mm: float | None,
    normal_maximum_diameter_mm: float,
) -> None:
    for name, value in (
        ("minimum diameter", minimum_diameter_mm),
        ("normal maximum diameter", normal_maximum_diameter_mm),
    ):
        if value is not None and (
            not _is_finite_number(value) or float(value) <= 0.0
        ):
            raise ValueError(f"{name} must be a positive finite number")
    if (
        minimum_diameter_mm is not None
        and minimum_diameter_mm > normal_maximum_diameter_mm
    ):
        raise ValueError(
            "minimum diameter must not exceed normal maximum diameter"
        )


def measurement_diameter_mm(measurement: dict[str, Any]) -> float | None:
    diameter = measurement.get("diameter")
    if not isinstance(diameter, dict):
        return None
    diameter_m = diameter.get("diameter_m")
    if not _is_finite_number(diameter_m) or float(diameter_m) <= 0.0:
        return None
    return float(diameter_m) * 1000.0


def classify_diameter_mm(
    diameter_mm: float | None,
    minimum_diameter_mm: float | None,
    normal_maximum_diameter_mm: float,
) -> str:
    if diameter_mm is None:
        return "unavailable"
    if minimum_diameter_mm is not None and diameter_mm < minimum_diameter_mm:
        return "below_minimum"
    if diameter_mm > normal_maximum_diameter_mm:
        return "oversized"
    return "normal"


def _is_finite_number(value: object) -> bool:
    return (
        not isinstance(value, bool)
        and isinstance(value, (int, float))
        and math.isfinite(value)
    )


def validate_capture_request(message: dict[str, Any]) -> str:
    actual_fields = set(message)
    if actual_fields != CAPTURE_REQUEST_FIELDS:
        raise ProtocolError(
            f"invalid fields: missing={sorted(CAPTURE_REQUEST_FIELDS - actual_fields)}, "
            f"extra={sorted(actual_fields - CAPTURE_REQUEST_FIELDS)}"
        )
    if message["protocol_version"] != PROTOCOL_VERSION:
        raise ProtocolError(f"protocol_version must be {PROTOCOL_VERSION}")
    if message["type"] != "capture_request":
        raise ProtocolError("type must be 'capture_request'")
    request_id = message["request_id"]
    if not isinstance(request_id, str) or not request_id.strip():
        raise ProtocolError("request_id must be a non-empty string")
    if message["camera_frame"] != CAMERA_FRAME:
        raise ProtocolError(f"camera_frame must be {CAMERA_FRAME!r}")
    if not _is_finite_number(message["timestamp"]):
        raise ProtocolError("timestamp must be a finite number")
    return request_id


def decode_request(payload: bytes) -> dict[str, Any]:
    try:
        text = payload.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise ProtocolError("request is not valid UTF-8") from exc

    def reject_non_standard_number(value: str) -> None:
        raise ValueError(f"non-standard JSON number {value!r}")

    try:
        message = json.loads(text, parse_constant=reject_non_standard_number)
    except (json.JSONDecodeError, ValueError) as exc:
        raise ProtocolError(f"request is not valid JSON: {exc}") from exc
    if not isinstance(message, dict):
        raise ProtocolError("request must be a JSON object")
    return message


def encode_line(message: dict[str, Any]) -> bytes:
    return (
        json.dumps(
            message,
            ensure_ascii=False,
            allow_nan=False,
            separators=(",", ":"),
        ).encode("utf-8")
        + b"\n"
    )


def receive_line(connection: socket.socket) -> bytes:
    data = bytearray()
    while True:
        try:
            chunk = connection.recv(
                min(4096, MAXIMUM_MESSAGE_BYTES + 1 - len(data))
            )
        except socket.timeout as exc:
            raise ProtocolError("timed out waiting for request newline") from exc
        if not chunk:
            raise ProtocolError("client disconnected before request newline")
        data.extend(chunk)
        if len(data) > MAXIMUM_MESSAGE_BYTES:
            raise ProtocolError(
                f"request exceeds {MAXIMUM_MESSAGE_BYTES} bytes"
            )
        newline = data.find(b"\n")
        if newline >= 0:
            if newline != len(data) - 1:
                raise ProtocolError("request contains bytes after one message")
            return bytes(data[:newline])


def make_target_response(
    request_id: str,
    detection: TargetDetection,
) -> dict[str, Any]:
    return {
        "protocol_version": PROTOCOL_VERSION,
        "type": "target_detection",
        "request_id": request_id,
        "frame_id": CAMERA_FRAME,
        "timestamp": detection.timestamp,
        "target_id": detection.target_id,
        "confidence": detection.confidence,
        "position_mm": {
            "x": detection.x_mm,
            "y": detection.y_mm,
            "z": detection.z_mm,
        },
        "orientation": None,
        "size_class": detection.size_class,
    }


def make_no_target_response(request_id: str, reason: str) -> dict[str, Any]:
    return {
        "protocol_version": PROTOCOL_VERSION,
        "type": "no_target",
        "request_id": request_id,
        "reason": reason,
    }


def make_error_response(
    request_id: str,
    code: str,
    message: str,
) -> dict[str, Any]:
    return {
        "protocol_version": PROTOCOL_VERSION,
        "type": "error",
        "request_id": request_id,
        "code": code,
        "message": message,
    }


def process_request(payload: bytes, backend: VisionBackend) -> dict[str, Any]:
    request_id = ""
    try:
        request = decode_request(payload)
        candidate_id = request.get("request_id")
        if isinstance(candidate_id, str):
            request_id = candidate_id
        request_id = validate_capture_request(request)
    except ProtocolError as exc:
        return make_error_response(request_id, "INVALID_REQUEST", str(exc))

    try:
        outcome = backend.capture()
    except CameraCaptureError as exc:
        LOGGER.exception("Camera capture failed for request %s", request_id)
        return make_error_response(request_id, "CAMERA_UNAVAILABLE", str(exc))
    except VisionInferenceError as exc:
        LOGGER.exception("Vision inference failed for request %s", request_id)
        return make_error_response(request_id, "INFERENCE_FAILED", str(exc))
    except Exception:
        LOGGER.exception("Unexpected failure for request %s", request_id)
        return make_error_response(
            request_id,
            "INTERNAL_ERROR",
            "unexpected vision server failure",
        )

    if outcome.detection is not None:
        return make_target_response(request_id, outcome.detection)
    return make_no_target_response(request_id, outcome.reason or "no_target")


class _ThreadedHTTPServer(ThreadingHTTPServer):
    allow_reuse_address = True
    daemon_threads = True


class VisionMJPEGServer:
    """Expose the backend's latest composite RGB/depth frame over HTTP."""

    def __init__(
        self,
        *,
        host: str,
        port: int,
        frame_buffer: MJPEGFrameBuffer,
    ) -> None:
        self.host = host
        self.port = port
        self.frame_buffer = frame_buffer
        self._server: _ThreadedHTTPServer | None = None
        self._thread: threading.Thread | None = None

    @property
    def bound_address(self) -> tuple[str, int]:
        if self._server is None:
            raise RuntimeError("MJPEG server has not been started")
        host, port = self._server.server_address[:2]
        return str(host), int(port)

    def start(self) -> None:
        if self._server is not None:
            return

        frame_buffer = self.frame_buffer

        class Handler(BaseHTTPRequestHandler):
            protocol_version = "HTTP/1.1"

            def do_OPTIONS(self) -> None:
                self.send_response(HTTPStatus.NO_CONTENT)
                self._send_common_headers()
                self.send_header("Access-Control-Allow-Methods", "GET, OPTIONS")
                self.send_header("Access-Control-Allow-Headers", "*")
                self.send_header("Content-Length", "0")
                self.end_headers()

            def do_GET(self) -> None:
                path = urlsplit(self.path).path
                if path == "/video":
                    self._serve_video()
                    return
                if path == "/health":
                    self._serve_health()
                    return
                self.send_error(HTTPStatus.NOT_FOUND, "Not found")

            def _serve_health(self) -> None:
                payload = json.dumps(
                    {
                        "status": "ok",
                        "stream_ready": frame_buffer.ready,
                        "clients": frame_buffer.client_count,
                    },
                    separators=(",", ":"),
                ).encode("utf-8")
                self.send_response(HTTPStatus.OK)
                self._send_common_headers()
                self.send_header("Content-Type", "application/json; charset=utf-8")
                self.send_header("Content-Length", str(len(payload)))
                self.end_headers()
                self.wfile.write(payload)

            def _serve_video(self) -> None:
                try:
                    frame_buffer.add_client()
                except RuntimeError:
                    self.send_error(
                        HTTPStatus.SERVICE_UNAVAILABLE,
                        "Stream is shutting down",
                    )
                    return

                LOGGER.info("MJPEG client connected: %s", self.client_address)
                try:
                    self.send_response(HTTPStatus.OK)
                    self._send_common_headers()
                    self.send_header(
                        "Content-Type",
                        f"multipart/x-mixed-replace; boundary={MJPEG_BOUNDARY}",
                    )
                    self.send_header("Connection", "close")
                    self.end_headers()

                    sequence = -1
                    while True:
                        sequence, jpeg, closed = frame_buffer.wait_for_frame(
                            sequence,
                            timeout_seconds=2.0,
                        )
                        if closed:
                            break
                        if jpeg is None:
                            continue
                        part_header = (
                            f"--{MJPEG_BOUNDARY}\r\n"
                            "Content-Type: image/jpeg\r\n"
                            f"Content-Length: {len(jpeg)}\r\n\r\n"
                        ).encode("ascii")
                        self.wfile.write(part_header)
                        self.wfile.write(jpeg)
                        self.wfile.write(b"\r\n")
                        self.wfile.flush()
                except (BrokenPipeError, ConnectionAbortedError, ConnectionResetError):
                    pass
                except OSError as exc:
                    LOGGER.debug("MJPEG client write failed: %s", exc)
                finally:
                    frame_buffer.remove_client()
                    LOGGER.info("MJPEG client disconnected: %s", self.client_address)

            def _send_common_headers(self) -> None:
                self.send_header("Access-Control-Allow-Origin", "*")
                self.send_header("Cache-Control", "no-store, no-cache, must-revalidate")
                self.send_header("Pragma", "no-cache")
                self.send_header("Expires", "0")

            def log_message(self, message_format: str, *args: Any) -> None:
                LOGGER.debug(
                    "MJPEG HTTP %s - %s",
                    self.client_address,
                    message_format % args,
                )

        server = _ThreadedHTTPServer((self.host, self.port), Handler)
        thread = threading.Thread(
            target=server.serve_forever,
            name="vision-mjpeg-http",
            daemon=True,
        )
        self._server = server
        self._thread = thread
        thread.start()
        host, port = self.bound_address
        LOGGER.info("Vision MJPEG stream listening on http://%s:%s/video", host, port)

    def close(self) -> None:
        server = self._server
        thread = self._thread
        self._server = None
        self._thread = None
        self.frame_buffer.close()
        if server is not None:
            server.shutdown()
            server.server_close()
        if thread is not None:
            thread.join(timeout=2.0)


class VisionTCPServer:
    def __init__(
        self,
        *,
        host: str,
        port: int,
        socket_timeout_seconds: float,
        backend: VisionBackend,
    ) -> None:
        self.host = host
        self.port = port
        self.socket_timeout_seconds = socket_timeout_seconds
        self.backend = backend
        self._listener: socket.socket | None = None

    @property
    def bound_address(self) -> tuple[str, int]:
        if self._listener is None:
            raise RuntimeError("Server has not been started")
        host, port = self._listener.getsockname()[:2]
        return str(host), int(port)

    def start(self) -> None:
        if self._listener is not None:
            return
        self.backend.start()
        listener = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        listener.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        try:
            listener.bind((self.host, self.port))
            listener.listen()
        except Exception:
            listener.close()
            self.backend.close()
            raise
        self._listener = listener
        host, port = self.bound_address
        LOGGER.info("Vision TCP Server listening on %s:%s", host, port)

    def serve_forever(self, *, max_requests: int = 0) -> None:
        if self._listener is None:
            self.start()
        assert self._listener is not None
        has_idle_service = callable(getattr(self.backend, "service_idle", None))
        self._listener.settimeout(0.01 if has_idle_service else 0.1)
        handled_requests = 0
        while max_requests == 0 or handled_requests < max_requests:
            assert self._listener is not None
            try:
                connection, address = self._listener.accept()
            except socket.timeout:
                self._service_backend_idle()
                continue
            with connection:
                connection.settimeout(self.socket_timeout_seconds)
                self._handle_connection(connection, address)
            handled_requests += 1
            self._poll_backend_events()

    def _service_backend_idle(self) -> None:
        service = getattr(self.backend, "service_idle", None)
        if callable(service):
            try:
                service()
            except Exception as exc:
                LOGGER.warning("Backend idle processing failed: %s", exc)
            return
        self._poll_backend_events()

    def _poll_backend_events(self) -> None:
        poll = getattr(self.backend, "poll_display_events", None)
        if callable(poll):
            try:
                poll()
            except Exception as exc:
                LOGGER.warning("Preview event handling failed: %s", exc)

    def _handle_connection(
        self,
        connection: socket.socket,
        address: tuple[Any, ...],
    ) -> None:
        started = time.perf_counter()
        try:
            payload = receive_line(connection)
            response = process_request(payload, self.backend)
        except ProtocolError as exc:
            response = make_error_response("", "INVALID_REQUEST", str(exc))

        try:
            connection.sendall(encode_line(response))
        except OSError as exc:
            LOGGER.warning("Could not send response to %s: %s", address, exc)
            return

        elapsed_ms = (time.perf_counter() - started) * 1000.0
        LOGGER.info(
            "%s request_id=%r -> %s in %.1f ms",
            address,
            response.get("request_id"),
            response["type"],
            elapsed_ms,
        )

    def close(self) -> None:
        listener = self._listener
        self._listener = None
        if listener is not None:
            listener.close()
        self.backend.close()


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description=(
            "Serve SURF_26 RealSense + YOLO depth localization over Vision "
            "Gateway Protocol v1."
        )
    )
    parser.add_argument("--host", default="0.0.0.0")
    parser.add_argument("--port", type=int, default=9000)
    parser.add_argument(
        "--stream-host",
        default=DEFAULT_STREAM_HOST,
        help="MJPEG HTTP bind address",
    )
    parser.add_argument(
        "--stream-port",
        type=int,
        default=DEFAULT_STREAM_PORT,
        help="MJPEG HTTP port; the video endpoint is /video",
    )
    parser.add_argument(
        "--stream-jpeg-quality",
        type=int,
        default=DEFAULT_STREAM_JPEG_QUALITY,
        help="MJPEG JPEG quality from 1 to 100",
    )
    parser.add_argument(
        "--no-stream",
        action="store_true",
        help="Disable the MJPEG HTTP server",
    )
    parser.add_argument("--weights", type=Path, default=DEFAULT_WEIGHTS_PATH)
    parser.add_argument("--config", type=Path, default=DEFAULT_CONFIG_PATH)
    parser.add_argument("--imgsz", type=int, default=640)
    parser.add_argument("--conf", type=float, default=0.5)
    parser.add_argument(
        "--min-diameter-mm",
        type=float,
        default=DEFAULT_MINIMUM_DIAMETER_MM,
        help=(
            "Only return targets whose measured longest planar diameter is "
            f"at least this value in millimetres (default: "
            f"{DEFAULT_MINIMUM_DIAMETER_MM:g})"
        ),
    )
    parser.add_argument(
        "--normal-max-diameter-mm",
        "--max-diameter-mm",
        dest="normal_max_diameter_mm",
        type=float,
        default=DEFAULT_NORMAL_MAXIMUM_DIAMETER_MM,
        help=(
            "Largest measured diameter classified as normal; larger targets "
            "are returned as oversized (default: "
            f"{DEFAULT_NORMAL_MAXIMUM_DIAMETER_MM:g}). "
            "--max-diameter-mm is retained as a compatible alias"
        ),
    )
    parser.add_argument(
        "--no-diameter-filter",
        action="store_true",
        help=(
            "Deprecated compatibility option retained for old commands; "
            "the protocol size policy remains enabled"
        ),
    )
    parser.add_argument(
        "--device",
        default="auto",
        help="'auto', 'cpu' or a CUDA device such as '0'",
    )
    parser.add_argument(
        "--serial",
        nargs="?",
        const="",
        default="941322072692",
        help=(
            "RealSense serial number; pass --serial with no value, or "
            "--serial=, to use any device"
        ),
    )
    parser.add_argument(
        "--warmup-frames",
        type=int,
        default=30,
        help="Discard this many camera frames at startup",
    )
    parser.add_argument(
        "--frame-timeout",
        type=float,
        default=5.0,
        help="Maximum seconds to wait for a RealSense frame",
    )
    parser.add_argument(
        "--socket-timeout",
        type=float,
        default=5.0,
        help="Maximum seconds to wait for a complete request line",
    )
    parser.add_argument(
        "--display",
        action="store_true",
        help="Continuously show live inference with masks, XYZ and diameter",
    )
    parser.add_argument(
        "--log-detections",
        action="store_true",
        help="Log confidence, diameter_mm and position_mm for every result",
    )
    parser.add_argument(
        "--max-requests",
        type=int,
        default=0,
        help="Stop after N requests; 0 means serve until interrupted",
    )
    parser.add_argument(
        "--log-level",
        choices=("DEBUG", "INFO", "WARNING", "ERROR"),
        default="INFO",
    )
    return parser


def validate_arguments(args: argparse.Namespace) -> None:
    if not args.host.strip():
        raise ValueError("--host must be non-empty")
    if not 1 <= args.port <= 65535:
        raise ValueError("--port must be between 1 and 65535")
    if not args.no_stream:
        if not args.stream_host.strip():
            raise ValueError("--stream-host must be non-empty")
        if not 1 <= args.stream_port <= 65535:
            raise ValueError("--stream-port must be between 1 and 65535")
        if args.host == args.stream_host and args.port == args.stream_port:
            raise ValueError("TCP and MJPEG servers cannot use the same address and port")
    if not 1 <= args.stream_jpeg_quality <= 100:
        raise ValueError("--stream-jpeg-quality must be between 1 and 100")
    if args.imgsz <= 0:
        raise ValueError("--imgsz must be positive")
    if not math.isfinite(args.conf) or not 0.0 <= args.conf <= 1.0:
        raise ValueError("--conf must be between 0 and 1")
    try:
        validate_size_thresholds(
            args.min_diameter_mm,
            args.normal_max_diameter_mm,
        )
    except ValueError as exc:
        raise ValueError(f"invalid size thresholds: {exc}") from exc
    if args.warmup_frames < 0:
        raise ValueError("--warmup-frames must be zero or positive")
    if not math.isfinite(args.frame_timeout) or args.frame_timeout <= 0:
        raise ValueError("--frame-timeout must be positive")
    if not math.isfinite(args.socket_timeout) or args.socket_timeout <= 0:
        raise ValueError("--socket-timeout must be positive")
    if args.max_requests < 0:
        raise ValueError("--max-requests must be zero or positive")


def main() -> int:
    args = build_parser().parse_args()
    logging.basicConfig(
        level=getattr(logging, args.log_level),
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
    server: VisionTCPServer | None = None
    stream_server: VisionMJPEGServer | None = None
    try:
        validate_arguments(args)
        stream_buffer = None if args.no_stream else MJPEGFrameBuffer()
        minimum_diameter_mm = args.min_diameter_mm
        if args.no_diameter_filter:
            LOGGER.warning(
                "--no-diameter-filter is deprecated and ignored because the "
                "new protocol requires below-minimum targets to be rejected"
            )
        backend = RealSenseVisionBackend(
            weights_path=args.weights,
            geometry_config_path=args.config,
            imgsz=args.imgsz,
            confidence=args.conf,
            compute_device=args.device,
            camera_serial=args.serial,
            warmup_frames=args.warmup_frames,
            frame_timeout_seconds=args.frame_timeout,
            display=args.display,
            log_detections=args.log_detections,
            minimum_diameter_mm=minimum_diameter_mm,
            normal_maximum_diameter_mm=args.normal_max_diameter_mm,
            stream_buffer=stream_buffer,
            stream_jpeg_quality=args.stream_jpeg_quality,
        )
        server = VisionTCPServer(
            host=args.host,
            port=args.port,
            socket_timeout_seconds=args.socket_timeout,
            backend=backend,
        )
        server.start()
        if stream_buffer is not None:
            stream_server = VisionMJPEGServer(
                host=args.stream_host,
                port=args.stream_port,
                frame_buffer=stream_buffer,
            )
            stream_server.start()
        server.serve_forever(max_requests=args.max_requests)
    except KeyboardInterrupt:
        LOGGER.info("Stopped by user")
        return 130
    except (OSError, RuntimeError, ValueError) as exc:
        LOGGER.error("Server failed: %s", exc)
        return 1
    finally:
        if stream_server is not None:
            stream_server.close()
        if server is not None:
            server.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
