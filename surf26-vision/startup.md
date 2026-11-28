# SURF_26 startup and shutdown on Ubuntu 22.04

在包含视觉与机械臂项目的完整工作区中，从根目录运行 `./start.sh` 可同时启动
视觉、控制 API 和网页。`./package.sh` 生成轻量部署包，在目标 Ubuntu 电脑运行 `./install.sh` 安装依赖。
部署命令见 [Ubuntu 一体化部署说明](../README.md)。

## 单独调试视觉服务

The full installation and validation guide is
[`UBUNTU_22_04_DEPLOYMENT.md`](UBUNTU_22_04_DEPLOYMENT.md). The commands below
assume the environment and model weights are already present.

## Vision service

```bash
source "$(conda info --base)/etc/profile.d/conda.sh"
conda activate surf26-vision
# Run from the surf26-vision source directory.

python 06_depth_localization/scripts/03_vision_tcp_server.py \
  --weights 05_model_training/runs/mushroom_formal_v2_20260809/weights/best.pt \
  --device auto --serial= \
  --host 0.0.0.0 --port 9000 \
  --stream-host 0.0.0.0 --stream-port 9100 \
  --min-diameter-mm 42 \
  --normal-max-diameter-mm 52 \
  --log-detections
```

Use `--stream-host 127.0.0.1` when the MJPEG debug stream should remain local.
Check it with `curl --fail http://127.0.0.1:9100/health`.

## Frontend

In another terminal:

```bash
cd 07_web_frontend
cp .env.example .env.local
# Edit .env.local when the robot backend or vision service is on another host.
npm install
npm run dev
```

The robot backend URL is configured with `VITE_API_BASE_URL` (normally port
8000). The vision URL is configured with `VITE_VISION_STREAM_BASE_URL` (port
9100). The Vite development server listens on port 5173.

## Shutdown

Press `Ctrl+C` in the frontend terminal and in the vision-service terminal.
Closing a browser tab does not stop either process.
