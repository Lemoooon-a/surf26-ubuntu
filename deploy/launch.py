"""Run the co-located Ubuntu robot console, API and vision server."""
import argparse
from contextlib import ExitStack
import os
from pathlib import Path
import signal
import socket
import subprocess
import sys
import time
from urllib.error import URLError
from urllib.request import ProxyHandler, build_opener

ROOT = Path(__file__).resolve().parents[1]
HOST = ROOT / "mushroom-picking-platform/host"
VISION = ROOT / "surf26-vision"
DIST = VISION / "07_web_frontend/dist"
WEIGHTS = VISION / "05_model_training/runs/mushroom_formal_v2_20260809/weights/best.pt"
LOCAL = "127.0.0.1"
HTTP = build_opener(ProxyHandler({}))


def verify_files():
    for path in (WEIGHTS, DIST / "index.html"):
        if not path.is_file():
            raise ValueError(f"缺少部署文件 {path}")
    sys.path.insert(0, str(HOST))
    from config.robot_runtime import load_robot_runtime_config

    vision = load_robot_runtime_config().vision_runtime
    if not vision.validated or vision.host not in (LOCAL, "localhost") or not vision.port:
        raise ValueError("同机启动需要 robot_runtime.json 中已验证的本机 vision_runtime 地址及端口")
    return vision.port


def self_check():
    from scripts.robot_web_api import build_parser
    from ultralytics import YOLO
    import cv2
    import pyrealsense2
    import torch

    build_parser()
    model = YOLO(str(WEIGHTS))
    if model.task != "segment":
        raise ValueError("配置的权重不是分割模型")
    print(f"自检通过。模型 {model.names}，OpenCV {cv2.__version__}，"
          f"CUDA 可用 {torch.cuda.is_available()}。")


def stop_process(proc):
    if proc.poll() is None:
        proc.send_signal(signal.SIGINT)
        try:
            proc.wait(timeout=10)
        except subprocess.TimeoutExpired:
            proc.kill()
            proc.wait()


def run(args, vision_port):
    services = []
    if not args.demo:
        services.append(("视觉", [VISION / "06_depth_localization/scripts/03_vision_tcp_server.py",
                                "--weights", WEIGHTS, "--host", LOCAL, "--port", str(vision_port),
                                "--stream-host", LOCAL, "--stream-port", "9100",
                                f"--serial={args.serial}", "--device", args.device, "--log-detections"],
                         "http://127.0.0.1:9100/health"))
    mode = "dry-run" if args.demo else args.mode
    robot = [HOST / "scripts/robot_web_api.py", "--host", LOCAL, "--port", "8000",
             "--mode", mode, "--vision-gateway", "fake" if args.demo else "socket",
             "--cors-origin", "http://127.0.0.1:5173", "--cors-origin", "http://localhost:5173"]
    if args.confirm_motion:
        robot.append("--confirm-motion")
    services.extend([
        ("控制 API", robot, "http://127.0.0.1:8000/api/health"),
        ("网页", ["-m", "http.server", "5173", "--bind", LOCAL, "--directory", DIST],
         "http://127.0.0.1:5173/index.html"),
    ])

    ports = [8000, 5173] if args.demo else [vision_port, 9100, 8000, 5173]
    if len(set(ports)) != len(ports):
        raise ValueError("视觉 TCP 与其他服务端口重复")
    for port in ports:
        with socket.socket() as sock:
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            sock.bind((LOCAL, port))

    children = {}
    def check_children():
        for name, child in children.items():
            if child.poll() is not None:
                raise RuntimeError(f"{name}已退出，退出码 {child.returncode}。请查看上方日志。")

    with ExitStack() as cleanup:
        for name, argv, url in services:
            proc = subprocess.Popen([sys.executable, *argv], start_new_session=True)
            cleanup.callback(stop_process, proc)
            children[name] = proc
            deadline = time.monotonic() + 120
            while True:
                check_children()
                try:
                    with HTTP.open(url, timeout=1) as response:
                        if response.status == 200:
                            break
                except (URLError, OSError):
                    pass
                if time.monotonic() >= deadline:
                    raise RuntimeError(f"{name}启动超时，请查看上方日志。")
                time.sleep(0.25)
        print(f"控制台 http://127.0.0.1:5173  模式 {mode}。按 Ctrl+C 停止。", flush=True)
        while True:
            check_children()
            time.sleep(0.5)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--check", action="store_true", help="验证运行环境、配置与模型")
    group.add_argument("--demo", action="store_true", help="无硬件演示，网页和 dry-run API")
    group.add_argument("--mode", choices=["read-only", "dry-run", "execute"], default="read-only")
    parser.add_argument("--confirm-motion", action="store_true", help="与 --mode execute 同时使用")
    parser.add_argument("--serial", default="", help="RealSense 序列号，默认自动选择")
    parser.add_argument("--device", default="auto", help="auto、cpu 或 CUDA 设备编号")
    args = parser.parse_args()
    if (args.mode == "execute") != args.confirm_motion:
        parser.error("真实运动需要同时指定 --mode execute --confirm-motion")
    os.environ.setdefault("YOLO_CONFIG_DIR", str(ROOT / ".cache/ultralytics"))
    os.environ.setdefault("MPLCONFIGDIR", str(ROOT / ".cache/matplotlib"))
    Path(os.environ["YOLO_CONFIG_DIR"]).mkdir(parents=True, exist_ok=True)
    vision_port = verify_files()
    if args.check:
        self_check()
    else:
        run(args, vision_port)


if __name__ == "__main__":
    def interrupt(signum, frame):
        raise KeyboardInterrupt

    signal.signal(signal.SIGTERM, interrupt)
    signal.signal(signal.SIGINT, interrupt)
    try:
        main()
    except KeyboardInterrupt:
        sys.exit(130)
    except (OSError, ValueError, RuntimeError, ImportError) as error:
        sys.exit(f"启动失败：{error}")
