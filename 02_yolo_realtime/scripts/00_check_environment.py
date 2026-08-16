"""Check Python, PyTorch, Ultralytics, OpenCV, and RealSense."""

import platform
import sys

import cv2
import numpy as np
import pyrealsense2 as rs
import torch
import ultralytics


def main() -> int:
    print("===== Python =====")
    print("Version:", sys.version.replace("\n", " "))
    print("Executable:", sys.executable)
    print("Platform:", platform.platform())

    print("\n===== Packages =====")
    print("PyTorch:", torch.__version__)
    print("Ultralytics:", ultralytics.__version__)
    print("OpenCV:", cv2.__version__)
    print("NumPy:", np.__version__)

    print("\n===== Compute =====")
    print("CUDA available:", torch.cuda.is_available())
    if torch.cuda.is_available():
        print("CUDA version:", torch.version.cuda)
        print("GPU:", torch.cuda.get_device_name(0))
        print(
            "GPU memory:",
            round(
                torch.cuda.get_device_properties(0).total_memory
                / 1024**3,
                2,
            ),
            "GB",
        )
    else:
        print("Device: CPU")

    print("\n===== RealSense =====")
    devices = rs.context().query_devices()
    if len(devices) == 0:
        print("No RealSense device found.")
        return 1

    for index, device in enumerate(devices, start=1):
        print(f"Device {index}:")
        print("  Name:", device.get_info(rs.camera_info.name))
        print("  Serial:", device.get_info(rs.camera_info.serial_number))
        print("  Firmware:", device.get_info(rs.camera_info.firmware_version))
        if device.supports(rs.camera_info.usb_type_descriptor):
            print(
                "  USB:",
                device.get_info(rs.camera_info.usb_type_descriptor),
            )

    print("\nEnvironment check passed.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

