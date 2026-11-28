#!/usr/bin/env bash
# Build from the working tree, including the trained model and local calibration.
set -euo pipefail
root=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd -P)
cd "$root"
if [[ $(uname -sm) != 'Linux x86_64' ]]; then
    echo '请在 x86_64 Ubuntu 构建此部署包。' >&2
    exit 1
fi
out="$root/release"
mkdir -p "$out"
exec 9>"$out/.build.lock"
flock -n 9 || { echo '已有打包任务正在运行。' >&2; exit 1; }
stage=$(mktemp -d "$out/.build.XXXXXXXX")
trap 'rm -rf -- "$stage"' EXIT
app="$stage/surf26-ubuntu"
ui=surf26-vision/07_web_frontend
model=surf26-vision/05_model_training/runs/mushroom_formal_v2_20260809/weights/best.pt

mkdir -p "$app"
cp --parents start.sh install.sh README.md deploy/{launch.py,70-surf26-usb.rules} "$model" \
    mushroom-picking-platform/host/requirements.txt surf26-vision/requirements-ubuntu.txt \
    surf26-vision/06_depth_localization/config/geometry_config.json \
    surf26-vision/06_depth_localization/scripts/{03_vision_tcp_server,geometry_measurement}.py "$app"
host=mushroom-picking-platform/host
find "$host" -type d \( -name '.*' -o -name tests -o -name runtime -o -name __pycache__ \) -prune \
    -o -type f \( -name '*.py' -o -name '*.json' \) -exec cp --parents -t "$app" {} +

# Build the current console, with fixed same-machine URLs independent of .env.local.
if [[ ! -x "$ui/node_modules/.bin/vite" ]]; then
    npm --prefix "$ui" ci
fi
VITE_API_BASE_URL=http://127.0.0.1:8000 VITE_VISION_STREAM_BASE_URL=http://127.0.0.1:9100 \
    npm --prefix "$ui" run build -- --outDir "$app/$ui/dist"
archive=surf26-ubuntu-x86_64.tar.gz
tar -czf "$stage/$archive" -C "$stage" surf26-ubuntu
(cd "$stage" && sha256sum "$archive" > "$archive.sha256")
mv -f "$stage/$archive" "$stage/$archive.sha256" "$out/"
printf '部署包已生成：%s/%s\n' "$out" "$archive"
