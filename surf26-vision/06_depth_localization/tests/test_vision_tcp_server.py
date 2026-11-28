from __future__ import annotations

import importlib.util
import json
from pathlib import Path
import socket
import sys
import threading
import unittest


SCRIPT_PATH = (
    Path(__file__).resolve().parents[1]
    / "scripts"
    / "03_vision_tcp_server.py"
)
SPEC = importlib.util.spec_from_file_location("vision_tcp_server", SCRIPT_PATH)
if SPEC is None or SPEC.loader is None:
    raise RuntimeError(f"Cannot load {SCRIPT_PATH}")
server_module = importlib.util.module_from_spec(SPEC)
sys.modules[SPEC.name] = server_module
SPEC.loader.exec_module(server_module)


def capture_request(request_id: str = "capture-test") -> dict[str, object]:
    return {
        "protocol_version": 1,
        "type": "capture_request",
        "request_id": request_id,
        "camera_frame": "camera_color_optical_frame",
        "timestamp": 1786060800.0,
    }


class FakeBackend:
    def __init__(self, outcome: object) -> None:
        self.outcome = outcome
        self.started = False
        self.closed = False
        self.capture_count = 0

    def start(self) -> None:
        self.started = True

    def capture(self) -> object:
        self.capture_count += 1
        if isinstance(self.outcome, Exception):
            raise self.outcome
        return self.outcome

    def close(self) -> None:
        self.closed = True


class VisionTCPServerTests(unittest.TestCase):
    def test_idle_service_continuously_refreshes_preview(self) -> None:
        backend = server_module.RealSenseVisionBackend(
            weights_path=Path("model.pt"),
            geometry_config_path=Path("geometry.json"),
            imgsz=640,
            confidence=0.5,
            compute_device="cpu",
            camera_serial="",
            warmup_frames=0,
            frame_timeout_seconds=1.0,
            display=True,
            log_detections=False,
        )
        outcome = server_module.CaptureOutcome(
            detection=None,
            reason="no_mushroom_detected",
        )
        shown: list[object] = []
        backend._capture_frame = lambda: (outcome, object(), object(), [], 7)
        backend._show_preview = (
            lambda color_image, instances, result: shown.append(
                (color_image, instances, result)
            )
        )
        backend.service_idle()
        self.assertEqual(len(shown), 1)
        self.assertIs(shown[0][2], outcome)

    def test_detection_log_contains_confidence_and_position(self) -> None:
        backend = server_module.RealSenseVisionBackend(
            weights_path=Path("model.pt"),
            geometry_config_path=Path("geometry.json"),
            imgsz=640,
            confidence=0.5,
            compute_device="cpu",
            camera_serial="",
            warmup_frames=0,
            frame_timeout_seconds=1.0,
            display=False,
            log_detections=True,
        )
        outcome = server_module.CaptureOutcome(
            detection=server_module.TargetDetection(
                timestamp=1786060800.25,
                target_id=None,
                confidence=0.95,
                x_mm=12.4,
                y_mm=-35.1,
                z_mm=428.7,
                size_class="oversized",
                source_instance_id=2,
                diameter_mm=55.4,
            )
        )
        with self.assertLogs(server_module.LOGGER, level="INFO") as captured:
            backend._log_outcome(outcome, frame_number=42)
        message = captured.output[0]
        self.assertIn("confidence=0.950", message)
        self.assertIn("diameter_mm=55.4", message)
        self.assertIn("size_class=oversized", message)
        self.assertIn("position_mm=(x=12.4, y=-35.1, z=428.7)", message)

    def test_serial_option_accepts_no_value_for_powershell(self) -> None:
        args = server_module.build_parser().parse_args(["--serial"])
        self.assertEqual(args.serial, "")

    def test_preview_and_detection_log_options_are_opt_in(self) -> None:
        defaults = server_module.build_parser().parse_args([])
        enabled = server_module.build_parser().parse_args(
            ["--display", "--log-detections"]
        )
        self.assertFalse(defaults.display)
        self.assertFalse(defaults.log_detections)
        self.assertTrue(enabled.display)
        self.assertTrue(enabled.log_detections)

    def test_size_thresholds_default_to_42_to_52_mm_and_are_validated(self) -> None:
        defaults = server_module.build_parser().parse_args([])
        filtered = server_module.build_parser().parse_args(
            ["--min-diameter-mm", "42", "--max-diameter-mm", "80"]
        )
        self.assertEqual(defaults.min_diameter_mm, 42.0)
        self.assertEqual(defaults.normal_max_diameter_mm, 52.0)
        self.assertFalse(defaults.no_diameter_filter)
        self.assertEqual(filtered.min_diameter_mm, 42.0)
        self.assertEqual(filtered.normal_max_diameter_mm, 80.0)
        server_module.validate_arguments(filtered)

        invalid = server_module.build_parser().parse_args(
            ["--min-diameter-mm", "80", "--max-diameter-mm", "40"]
        )
        with self.assertRaisesRegex(ValueError, "minimum diameter"):
            server_module.validate_arguments(invalid)

        explicit_name = server_module.build_parser().parse_args(
            ["--normal-max-diameter-mm", "55"]
        )
        self.assertEqual(explicit_name.normal_max_diameter_mm, 55.0)
        server_module.validate_arguments(explicit_name)

    def test_mjpeg_stream_is_enabled_on_port_9100_by_default(self) -> None:
        defaults = server_module.build_parser().parse_args([])
        self.assertFalse(defaults.no_stream)
        self.assertEqual(defaults.stream_host, "127.0.0.1")
        self.assertEqual(defaults.stream_port, 9100)
        self.assertEqual(defaults.stream_jpeg_quality, 80)

    def test_mjpeg_health_and_video_endpoints(self) -> None:
        frame_buffer = server_module.MJPEGFrameBuffer()
        stream_server = server_module.VisionMJPEGServer(
            host="127.0.0.1",
            port=0,
            frame_buffer=frame_buffer,
        )
        stream_server.start()
        fake_jpeg = b"\xff\xd8fake-jpeg\xff\xd9"
        frame_buffer.publish(fake_jpeg)
        host, port = stream_server.bound_address
        try:
            with socket.create_connection((host, port), timeout=2.0) as client:
                client.sendall(
                    b"GET /health HTTP/1.1\r\n"
                    + f"Host: {host}:{port}\r\n".encode("ascii")
                    + b"Connection: close\r\n\r\n"
                )
                health = bytearray()
                while True:
                    chunk = client.recv(4096)
                    if not chunk:
                        break
                    health.extend(chunk)
            self.assertIn(b"200 OK", health)
            self.assertIn(b'"stream_ready":true', health)

            with socket.create_connection((host, port), timeout=2.0) as client:
                client.sendall(
                    b"GET /video HTTP/1.1\r\n"
                    + f"Host: {host}:{port}\r\n".encode("ascii")
                    + b"Connection: close\r\n\r\n"
                )
                video = bytearray()
                while fake_jpeg not in video:
                    video.extend(client.recv(4096))
            self.assertIn(b"200 OK", video)
            self.assertIn(
                b"multipart/x-mixed-replace; boundary=frame",
                video,
            )
            self.assertIn(b"Content-Type: image/jpeg", video)
            self.assertIn(fake_jpeg, video)
        finally:
            stream_server.close()

    def test_validate_capture_request_is_strict(self) -> None:
        request = capture_request()
        self.assertEqual(
            server_module.validate_capture_request(request),
            "capture-test",
        )
        request["extra"] = True
        with self.assertRaises(server_module.ProtocolError):
            server_module.validate_capture_request(request)

    def test_target_detection_rejects_invalid_size_class(self) -> None:
        with self.assertRaisesRegex(ValueError, "size_class"):
            server_module.TargetDetection(
                timestamp=1786060800.25,
                target_id=None,
                confidence=0.95,
                x_mm=12.4,
                y_mm=-35.1,
                z_mm=428.7,
                size_class="too_large",
            )

    def test_selects_highest_confidence_valid_geometry(self) -> None:
        instances = [
            {
                "instance_id": 1,
                "confidence": 0.99,
                "measurement": {"status": "LOW_CONFIDENCE"},
            },
            {
                "instance_id": 2,
                "confidence": 0.72,
                "measurement": {
                    "status": "OK",
                    "surface": {"center_xyz_m": [0.01, -0.02, 0.40]},
                    "diameter": {"diameter_m": 0.045},
                },
            },
            {
                "instance_id": 3,
                "confidence": 0.91,
                "measurement": {
                    "status": "OK",
                    "surface": {"center_xyz_m": [0.03, 0.04, 0.50]},
                    "diameter": {"diameter_m": 0.046},
                },
            },
        ]
        outcome = server_module.select_capture_outcome(
            instances=instances,
            capture_timestamp=1786060800.25,
            frame_number=42,
        )
        self.assertIsNotNone(outcome.detection)
        self.assertEqual(outcome.detection.confidence, 0.91)
        self.assertEqual(outcome.detection.target_id, None)
        self.assertEqual(outcome.detection.size_class, "normal")
        self.assertEqual(outcome.detection.source_instance_id, 3)
        self.assertAlmostEqual(outcome.detection.x_mm, 30.0)
        self.assertAlmostEqual(outcome.detection.y_mm, 40.0)
        self.assertAlmostEqual(outcome.detection.z_mm, 500.0)

    def test_no_detection_and_invalid_geometry_have_distinct_reasons(self) -> None:
        empty = server_module.select_capture_outcome(
            instances=[],
            capture_timestamp=1.0,
            frame_number=1,
        )
        invalid = server_module.select_capture_outcome(
            instances=[
                {
                    "confidence": 0.8,
                    "measurement": {"status": "PLANE_FIT_FAILED"},
                }
            ],
            capture_timestamp=1.0,
            frame_number=1,
        )
        self.assertEqual(empty.reason, "no_mushroom_detected")
        self.assertEqual(invalid.reason, "no_target_with_valid_geometry")

    def test_normal_and_oversized_share_the_same_candidate_ranking(self) -> None:
        instances = [
            {
                "instance_id": 1,
                "confidence": 0.99,
                "measurement": {
                    "status": "OK",
                    "surface": {"center_xyz_m": [0.01, 0.01, 0.40]},
                    "diameter": {"diameter_m": 0.030},
                },
            },
            {
                "instance_id": 2,
                "confidence": 0.72,
                "measurement": {
                    "status": "OK",
                    "surface": {"center_xyz_m": [0.02, 0.02, 0.45]},
                    "diameter": {"diameter_m": 0.060},
                },
            },
            {
                "instance_id": 3,
                "confidence": 0.95,
                "measurement": {
                    "status": "OK",
                    "surface": {"center_xyz_m": [0.03, 0.03, 0.50]},
                    "diameter": {"diameter_m": 0.090},
                },
            },
        ]
        outcome = server_module.select_capture_outcome(
            instances=instances,
            capture_timestamp=1786060800.25,
            frame_number=42,
            minimum_diameter_mm=42.0,
            normal_maximum_diameter_mm=52.0,
        )
        self.assertIsNotNone(outcome.detection)
        self.assertEqual(outcome.detection.source_instance_id, 3)
        self.assertAlmostEqual(outcome.detection.diameter_mm, 90.0)
        self.assertEqual(outcome.detection.size_class, "oversized")

    def test_size_class_includes_exact_normal_boundary_values(self) -> None:
        for diameter_m in (0.042, 0.052):
            with self.subTest(diameter_m=diameter_m):
                outcome = server_module.select_capture_outcome(
                    instances=[
                        {
                            "instance_id": 1,
                            "confidence": 0.90,
                            "measurement": {
                                "status": "OK",
                                "surface": {
                                    "center_xyz_m": [0.01, 0.01, 0.40]
                                },
                                "diameter": {"diameter_m": diameter_m},
                            },
                        }
                    ],
                    capture_timestamp=1786060800.25,
                    frame_number=42,
                    minimum_diameter_mm=42.0,
                    normal_maximum_diameter_mm=52.0,
                )
                self.assertIsNotNone(outcome.detection)
                self.assertEqual(outcome.detection.size_class, "normal")

    def test_below_minimum_targets_return_recommended_no_target_reason(self) -> None:
        instances = [
            {
                "instance_id": 1,
                "confidence": 0.90,
                "measurement": {
                    "status": "OK",
                    "surface": {"center_xyz_m": [0.01, 0.01, 0.40]},
                    "diameter": {"diameter_m": 0.030},
                },
            },
            {
                "instance_id": 2,
                "confidence": 0.80,
                "measurement": {
                    "status": "OK",
                    "surface": {"center_xyz_m": [0.02, 0.02, 0.45]},
                    "diameter": {"diameter_m": 0.041},
                },
            },
        ]
        outcome = server_module.select_capture_outcome(
            instances=instances,
            capture_timestamp=1786060800.25,
            frame_number=42,
            minimum_diameter_mm=42.0,
            normal_maximum_diameter_mm=52.0,
        )
        self.assertIsNone(outcome.detection)
        self.assertEqual(outcome.reason, "below_minimum_size")

    def test_diameter_filter_rejects_missing_measurement(self) -> None:
        outcome = server_module.select_capture_outcome(
            instances=[
                {
                    "instance_id": 1,
                    "confidence": 0.90,
                    "measurement": {
                        "status": "OK",
                        "surface": {"center_xyz_m": [0.01, 0.01, 0.40]},
                    },
                }
            ],
            capture_timestamp=1786060800.25,
            frame_number=42,
            minimum_diameter_mm=42.0,
            normal_maximum_diameter_mm=52.0,
        )
        self.assertIsNone(outcome.detection)
        self.assertEqual(outcome.reason, "no_target_with_valid_diameter")

    def test_process_request_maps_camera_failure_to_protocol_error(self) -> None:
        backend = FakeBackend(
            server_module.CameraCaptureError("camera is disconnected")
        )
        with self.assertLogs(server_module.LOGGER, level="ERROR"):
            response = server_module.process_request(
                server_module.encode_line(capture_request())[:-1],
                backend,
            )
        self.assertEqual(response["type"], "error")
        self.assertEqual(response["request_id"], "capture-test")
        self.assertEqual(response["code"], "CAMERA_UNAVAILABLE")

    def test_one_connection_one_valid_target_response(self) -> None:
        detection = server_module.TargetDetection(
            timestamp=1786060800.25,
            target_id=None,
            confidence=0.95,
            x_mm=12.4,
            y_mm=-35.1,
            z_mm=428.7,
            size_class="normal",
        )
        backend = FakeBackend(server_module.CaptureOutcome(detection=detection))
        server = server_module.VisionTCPServer(
            host="127.0.0.1",
            port=0,
            socket_timeout_seconds=2.0,
            backend=backend,
        )
        server.start()
        worker = threading.Thread(
            target=server.serve_forever,
            kwargs={"max_requests": 1},
            daemon=True,
        )
        worker.start()
        try:
            with socket.create_connection(server.bound_address, timeout=2.0) as client:
                client.sendall(server_module.encode_line(capture_request()))
                received = bytearray()
                while not received.endswith(b"\n"):
                    received.extend(client.recv(4096))
            response = json.loads(received.decode("utf-8"))
            self.assertEqual(response["type"], "target_detection")
            self.assertEqual(response["request_id"], "capture-test")
            self.assertEqual(response["frame_id"], "camera_color_optical_frame")
            self.assertEqual(response["position_mm"]["z"], 428.7)
            self.assertEqual(response["size_class"], "normal")
            self.assertEqual(
                set(response),
                {
                    "protocol_version",
                    "type",
                    "request_id",
                    "frame_id",
                    "timestamp",
                    "target_id",
                    "confidence",
                    "position_mm",
                    "orientation",
                    "size_class",
                },
            )
            self.assertIsNone(response["orientation"])
            self.assertIsNone(response["target_id"])
        finally:
            worker.join(timeout=2.0)
            server.close()
        self.assertFalse(worker.is_alive())
        self.assertTrue(backend.started)
        self.assertTrue(backend.closed)
        self.assertEqual(backend.capture_count, 1)


if __name__ == "__main__":
    unittest.main()
