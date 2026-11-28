#!/usr/bin/env bash
set -euo pipefail
root=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd -P)
cd "$root"
unset PYTHONHOME PYTHONPATH
export PYTHONNOUSERSITE=1

if [[ -n ${SURF_PYTHON:-} ]]; then
    python=$SURF_PYTHON
elif [[ -x "$root/.venv/bin/python" ]]; then
    python="$root/.venv/bin/python"
elif [[ -f package.sh ]] && command -v conda >/dev/null; then
    python=$(conda run -n surf26-vision python -c 'import sys; print(sys.executable)')
else
    echo '请先在此目录执行 ./install.sh 安装依赖，然后重新启动。' >&2
    exit 1
fi
exec "$python" deploy/launch.py "$@"
