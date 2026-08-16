"""Preview aligned RealSense color and depth streams."""

import cv2
import numpy as np
import pyrealsense2 as rs


DISPLAY_WIDTH = 640
DISPLAY_HEIGHT = 360
DEPTH_PATCH_RADIUS = 5


def median_depth_meters(
    depth_image: np.ndarray,
    center_x: int,
    center_y: int,
    depth_scale: float,
) -> float:
    """Return the median valid depth in a small patch around the center."""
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
    pipeline = rs.pipeline()
    config = rs.config()

    config.enable_stream(rs.stream.depth, 848, 480, rs.format.z16, 30)
    config.enable_stream(rs.stream.color, 1280, 720, rs.format.bgr8, 30)

    print("正在启动 RealSense...")
    profile = pipeline.start(config)
    device = profile.get_device()
    align = rs.align(rs.stream.color)
    depth_scale = device.first_depth_sensor().get_depth_scale()

    device_name = device.get_info(rs.camera_info.name)
    serial = device.get_info(rs.camera_info.serial_number)
    usb_type = (
        device.get_info(rs.camera_info.usb_type_descriptor)
        if device.supports(rs.camera_info.usb_type_descriptor)
        else "不可用"
    )

    print("设备：", device_name)
    print("序列号：", serial)
    print("USB：", usb_type)
    print("按 Q 或 Esc 退出。")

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

            center_x = color_image.shape[1] // 2
            center_y = color_image.shape[0] // 2
            center_distance_m = median_depth_meters(
                depth_image,
                center_x,
                center_y,
                depth_scale,
            )

            cv2.drawMarker(
                color_image,
                (center_x, center_y),
                (0, 255, 0),
                cv2.MARKER_CROSS,
                24,
                2,
            )
            cv2.rectangle(
                color_image,
                (
                    center_x - DEPTH_PATCH_RADIUS,
                    center_y - DEPTH_PATCH_RADIUS,
                ),
                (
                    center_x + DEPTH_PATCH_RADIUS,
                    center_y + DEPTH_PATCH_RADIUS,
                ),
                (0, 255, 0),
                1,
            )
            depth_text = (
                f"Center median depth: {center_distance_m:.3f} m"
                if center_distance_m > 0
                else "Center median depth: invalid"
            )
            cv2.putText(
                color_image,
                depth_text,
                (20, 40),
                cv2.FONT_HERSHEY_SIMPLEX,
                1.0,
                (0, 255, 0),
                2,
            )

            color_display = cv2.resize(
                color_image,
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
            cv2.imshow("RealSense Color | Aligned Depth", combined)

            key = cv2.waitKey(1) & 0xFF
            if key in (ord("q"), 27):
                break
    finally:
        pipeline.stop()
        cv2.destroyAllWindows()


if __name__ == "__main__":
    main()
