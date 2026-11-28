# 蘑菇采摘平台 · Ubuntu 部署

目标为 **Ubuntu 22.04 x86_64**。部署包只携带控制和视觉代码、标定配置、已构建的网页、蘑菇分割权重及安装清单。Python、PyTorch 和设备驱动在目标机联网安装一次，后续可以离线启动。

## 从 Git 克隆后启动

`main` 分支包含机械臂控制、视觉、正式蘑菇分割权重、YOLO 基础模型、已构建的网页和部署脚本。从可访问本机 SSH 的另一台 Ubuntu 设备执行以下命令，将 `工作站地址` 换成本机可达的 IP 或主机名（也可使用统一仓库自己的远程 Git 地址）。

```bash
git clone sd@工作站地址:/home/sd/surf2026 surf26-ubuntu
cd surf26-ubuntu
./install.sh
./start.sh
```

打开 http://127.0.0.1:5173 。无硬件时可用 `./start.sh --demo`。普通 Git 克隆即包含模型和网页，部署无需 Git LFS 或 Node.js。STM32 沿用板载固件；需要固件源码时，可另行执行 `git submodule update --init -- mushroom-picking-platform/firmware/stm32_motion_controller`（需具备固件仓库的访问权限）。

也可把完整 Git 历史和模型复制到另一台设备。在源仓库运行 `git bundle create release/surf26-ubuntu.bundle main`（先用 `mkdir -p release` 建立输出目录），复制生成的文件后运行 `git clone -b main ./surf26-ubuntu.bundle surf26-ubuntu`，然后执行相同的安装和启动命令。

## 使用部署包首次安装

复制 `release/surf26-ubuntu-x86_64.tar.gz` 及同名 `.sha256` 到目标机。在当前用户可写的最终安装目录解压，以普通用户运行安装脚本。系统包、驱动和 USB 权限配置会调用 sudo。

```bash
sha256sum -c surf26-ubuntu-x86_64.tar.gz.sha256
tar -xzf surf26-ubuntu-x86_64.tar.gz
cd surf26-ubuntu
./install.sh
./start.sh
```

安装脚本会识别 NVIDIA 显卡，也可用 `./install.sh --gpu` 或 `./install.sh --cpu` 指定模式。

- **GPU** 使用 Ubuntu 推荐的 NVIDIA 驱动和 PyTorch CUDA 13.0 wheel。现有驱动可用且版本符合要求时会直接复用。若新驱动需要重启，脚本会提示；重启后再次执行 `./install.sh --gpu`。安装完成前会用 PyTorch 在 GPU 上实际执行一次运算。[Ubuntu 驱动安装说明](https://ubuntu.com/server/docs/how-to/graphics/install-nvidia-drivers/) · [NVIDIA 兼容性说明](https://docs.nvidia.com/deploy/cuda-compatibility/latest/minor-version-compatibility.html)
- **CPU** 安装 CPU 版 PyTorch，适合无 NVIDIA 显卡的设备。两种模式都在本机 `.venv` 中安装 Python 项目依赖。脚本优先使用已有 Python 3.11，缺少时通过 uv 获取。目标机无需安装 Node.js 或系统 CUDA Toolkit。
- 系统库和设备权限由管理员预先配置时，可用 `./install.sh --gpu --python-only` 或 `./install.sh --cpu --python-only` 只安装应用依赖。此模式需要系统已提供 Python venv 支持。GPU 模式仍会验证显卡可用性。
- 首次安装需要访问 Ubuntu 软件源、PyPI、PyTorch 下载站，以及缺少 Python 3.11 时的 Python 下载源。GPU 版依赖在目标磁盘上占用数 GB。源码工作区之外部署新版时，建议解压到新目录，避免沿用上一版的文件。

## 日常启动

浏览器打开 **http://127.0.0.1:5173**。三个服务就绪后，终端会打印控制台地址和运行模式。默认启动真实视觉、只读机器人 API 和网页；需要接入可用的 RealSense D435i。按 **Ctrl+C** 一起关闭。

| 场景 | 启动命令 |
| --- | --- |
| 尚未接硬件，验证网页和模拟控制 API | `./start.sh --demo` |
| 接相机，只读查看，自动选择计算设备 | `./start.sh` |
| 接多台相机或需指定 CPU | `./start.sh --serial 相机序列号 --device cpu` |
| 接相机，用真实识别做模拟规划 | `./start.sh --mode dry-run` |
| 已接入并核对机械臂，允许执行真实运动 | `./start.sh --mode execute --confirm-motion` |

演示模式下相机预览显示离线。运行自检会加载蘑菇模型并检查配置，不占用相机。切换模式前先停止当前实例。真实运动沿用控制台原有的 Startup、Stop 和限位逻辑。

## 硬件与配置

- 相机使用 USB 3.x，当前用户需要相机 USB 访问权限，首次安装由脚本配置 D435i 和 CAN 适配器的 udev 权限，并安装 `libgl1`、`libglib2.0-0`、`libusb-1.0-0`。重新登录并插拔设备后权限生效。
- 实机模式需要 STM32、Feetech 串口和 gs_usb CAN 适配器。当前用户需具有串口及 USB 访问权限。可以用 `.venv/bin/python mushroom-picking-platform/host/scripts/list_hardware_devices.py` 枚举设备。STM32 沿用板上固件，部署包不执行刷写。
- 当前机器人的标定、工作区、扫描点和视觉 TCP 配置在 `mushroom-picking-platform/host/config/robot_runtime.json`，硬件 ID 在同目录的 `robot_hardware.py`。更换机械臂或相机安装位置后需重新核对标定。
- 同机启动仅监听回环地址。网页用 `5173`，控制 API 用 `8000`，视觉 HTTP 用 `9100`，视觉 TCP 读取上述 JSON 中的端口（当前 `9000`）。诊断地址分别为 `http://127.0.0.1:8000/api/health` 和 `http://127.0.0.1:9100/health`。

## 在源码工作区重新打包

在包含两个项目目录的工作区根目录运行：

```bash
./package.sh
```

构建机使用 Node.js 22.12+ 和 npm 重新构建当前网页。脚本从两个项目的当前工作目录读取运行代码、配置、依赖清单和 `mushroom_formal_v2_20260809/weights/best.pt`，然后更新 `release/` 中的包与校验文件。打包时无需安装 Python 推理环境。已有开发环境的源码工作区可用 `SURF_PYTHON=/绝对路径/python ./start.sh --check` 验证。
