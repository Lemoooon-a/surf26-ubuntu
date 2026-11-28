#!/usr/bin/env bash
set -euo pipefail
cd -- "$(dirname -- "${BASH_SOURCE[0]}")"
unset PYTHONHOME PYTHONPATH
export PYTHONNOUSERSITE=1

usage() {
    echo '用法：./install.sh [--gpu | --cpu] [--python-only]'
    echo '默认检测 NVIDIA 显卡；--python-only 适用于系统驱动和 USB 权限已配置的设备。'
}
mode=auto
system_setup=true
for arg in "$@"; do
    case "$arg" in
        --gpu|--cpu) [[ $mode == auto ]] || { usage >&2; exit 2; }; mode=${arg#--} ;;
        --python-only) system_setup=false ;;
        --help|-h) usage; exit 0 ;;
        *) usage >&2; exit 2 ;;
    esac
done
source /etc/os-release
if [[ $ID != ubuntu || $(uname -m) != x86_64 ]]; then
    echo '此安装脚本适用于 Ubuntu x86_64。' >&2
    exit 1
fi
exec 9>.install.lock
flock -n 9 || { echo '已有依赖安装任务正在运行。' >&2; exit 1; }

if [[ $mode == auto ]]; then
    mode=cpu
    for dev in /sys/bus/pci/devices/*; do
        if [[ -r $dev/vendor && $(<"$dev/vendor") == 0x10de && $(<"$dev/class") == 0x03* ]]; then
            mode=gpu
            break
        fi
    done
fi
echo "安装模式：$mode"
driver_ready() {
    local versions
    versions=$(nvidia-smi --query-gpu=driver_version --format=csv,noheader 2>/dev/null) || return 1
    [[ ${versions%%.*} =~ ^[0-9]+$ ]] && (( ${versions%%.*} >= 580 ))
}

if "$system_setup"; then
    sudo_cmd=()
    if (( EUID != 0 )); then sudo_cmd=(sudo); fi
    packages=(python3-venv ca-certificates libusb-1.0-0 libgl1 libglib2.0-0 udev)
    if [[ $mode == gpu ]] && ! driver_ready; then packages+=(ubuntu-drivers-common); fi
    "${sudo_cmd[@]}" apt-get update
    "${sudo_cmd[@]}" apt-get install -y "${packages[@]}"
    if [[ $mode == gpu ]] && ! driver_ready; then
        "${sudo_cmd[@]}" ubuntu-drivers install nvidia
        if ! driver_ready; then
            echo 'GPU 驱动尚未就绪。请重启后检查 nvidia-smi，确认驱动为 580 或以上，再执行 ./install.sh --gpu。' >&2
            exit 1
        fi
    fi
    "${sudo_cmd[@]}" install -m 0644 deploy/70-surf26-usb.rules /etc/udev/rules.d/70-surf26-usb.rules
    "${sudo_cmd[@]}" udevadm control --reload-rules
    operator=${SUDO_USER:-$(id -un)}
    if [[ $operator != root ]]; then
        "${sudo_cmd[@]}" usermod -aG dialout,video "$operator"
    fi
    echo '首次配置 USB 权限后请重新登录，并重新插拔相机和机器人 USB 设备。'
fi

# Ubuntu 22.04 ships Python 3.10. Obtain 3.11 locally for the pinned NumPy build.
if ! .venv/bin/python -m pip --version >/dev/null 2>&1; then
    if command -v python3.11 >/dev/null && python3.11 -m venv .venv; then
        :
    else
        /usr/bin/python3 -m venv .bootstrap
        .bootstrap/bin/python -m pip install uv
        .bootstrap/bin/uv venv --allow-existing --python 3.11 --seed .venv
    fi
fi
python=.venv/bin/python
"$python" -c 'import sys; assert sys.version_info[:2] == (3, 11), "项目 .venv 需要 Python 3.11"'
backend=cpu
if [[ $mode == gpu ]]; then backend=cu130; fi
"$python" -m pip install --index-url https://pypi.org/simple \
    --extra-index-url "https://download.pytorch.org/whl/$backend" \
    -c surf26-vision/requirements-ubuntu.txt \
    "torch==2.13.0+$backend" "torchvision==0.28.0+$backend"
"$python" -m pip install -r mushroom-picking-platform/host/requirements.txt \
    -r surf26-vision/requirements-ubuntu.txt
"$python" -m pip check
if [[ $mode == gpu ]]; then
    "$python" -c 'import torch; assert torch.cuda.is_available(), "PyTorch 未检测到可用 GPU"; torch.ones(1, device="cuda").add_(1).item(); print("GPU:", torch.cuda.get_device_name(0))'
fi
SURF_PYTHON="$PWD/$python" ./start.sh --check
echo '安装完成。运行 ./start.sh 启动，或 ./start.sh --demo 进行无硬件演示。'
