"""Enumerate connected RealSense devices and print essential information."""

import sys

import pyrealsense2 as rs


def safe_info(device: rs.device, key: rs.camera_info) -> str:
    if device.supports(key):
        return device.get_info(key)
    return "不支持/不可用"


def main() -> int:
    context = rs.context()
    devices = context.query_devices()

    if len(devices) == 0:
        print("未发现 RealSense 设备。")
        print("请检查 USB-C、USB 3.x 接口、数据线和 Windows 设备管理器。")
        return 1

    print(f"发现 {len(devices)} 台 RealSense：")

    for index, device in enumerate(devices, start=1):
        print()
        print(f"===== 设备 {index} =====")
        print("设备名称：", safe_info(device, rs.camera_info.name))
        print("序列号：", safe_info(device, rs.camera_info.serial_number))
        print("固件版本：", safe_info(device, rs.camera_info.firmware_version))
        print("产品线：", safe_info(device, rs.camera_info.product_line))
        print("产品 ID：", safe_info(device, rs.camera_info.product_id))
        print("USB 类型：", safe_info(device, rs.camera_info.usb_type_descriptor))

    print()
    print("检查完成。USB 类型应为 3.x。")
    return 0


if __name__ == "__main__":
    sys.exit(main())

