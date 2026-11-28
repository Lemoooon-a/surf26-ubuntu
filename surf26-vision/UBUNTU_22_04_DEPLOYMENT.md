# Ubuntu 22.04 GPU deployment

This is the deployment and smoke-test guide for `surf26-vision` on Ubuntu.
It treats the existing Miniforge environment as the baseline and does not
require a system CUDA Toolkit or `nvcc` because this repository contains no
custom CUDA extension.

## Tested platform

- Ubuntu 22.04
- Python 3.11.15 in Miniforge environment `surf26-vision`
- NVIDIA GeForce RTX 4060 Laptop GPU (8 GB class)
- NVIDIA driver 595.71.05
- Intel RealSense D435i, firmware 5.17.3.10, USB 3.2
- Node.js 22 LTS for the Vite frontend

The two CUDA version displays have different meanings:

- `nvidia-smi` reports the maximum CUDA compatibility exposed by the installed
  driver (13.2 on the tested machine).
- `torch.version.cuda` reports the CUDA runtime bundled in the installed
  PyTorch wheel (13.0 on the tested machine).

Driver compatibility 13.2 with a PyTorch CUDA 13.0 runtime is expected. Do not
install Ubuntu's `nvidia-cuda-toolkit`, replace the driver, or install a full
CUDA Toolkit for this repository.

## Environment

For an existing installation, activate and verify it; do not reinstall packages
that already match:

```bash
source /home/sd/miniforge3/etc/profile.d/conda.sh
conda activate surf26-vision
cd /home/sd/surf2026/surf26-vision

python -c 'import torch, torchvision, ultralytics, cv2, numpy, pyrealsense2, yaml; print(torch.__version__, torchvision.__version__, ultralytics.__version__, cv2.__version__, numpy.__version__, yaml.__version__); print(torch.cuda.is_available(), torch.cuda.get_device_name(0), torch.version.cuda)'
```

For a new machine only, create the Python shell from the maintainable bootstrap:

```bash
conda env create -f environment-ubuntu.yml
conda activate surf26-vision
```

Install the GPU framework separately from ordinary dependencies:

```bash
python -m pip install \
  torch==2.13.0+cu130 \
  torchvision==0.28.0+cu130 \
  --index-url https://download.pytorch.org/whl/cu130

python -m pip install -r requirements-ubuntu.txt
```

`requirements-ubuntu.txt` contains direct application dependencies, not a
machine-generated `pip freeze`. The older
`02_yolo_realtime/requirements-lock-local-cpu.txt` is a historical Windows/CPU
snapshot and must not be installed on this GPU deployment.

## Dependency and data flow

Stages 01–06 use one Python environment:

- Stages 01 and 03 use NumPy, OpenCV and `pyrealsense2`.
- Stage 02 adds PyTorch and Ultralytics.
- Stage 04 uses standard-library file handling plus NumPy/OpenCV for previews.
- Stage 05 uses PyTorch, Ultralytics and YAML dataset parsing.
- Stage 06 combines the stage 02/05 segmentation result with aligned stage 01/03
  depth and intrinsics.

Data moves through the repository as follows:

```text
D435i -> stage 03 RGB/depth/metadata
      -> stage 04 images/labels/dataset.yaml
      -> stage 05 trained best.pt
      -> stage 06 live or saved RGB-D localization
```

Model and capture files are deliberately ignored by Git. A clean checkout does
not include raw session images, depth frames, or trained weights.

## RealSense prerequisites and test

Use a USB 3.x data connection and close RealSense Viewer or any other process
that owns the camera. The Python wheel must be able to enumerate the device.
Some Linux installations also need the standard librealsense udev permissions;
only change system rules if enumeration demonstrates a permissions problem.

Device enumeration:

```bash
python 01_realsense_connection/scripts/00_check_device.py
```

Headless acquisition and geometry validation:

```bash
python 01_realsense_connection/scripts/03_validate_rgbd_geometry.py \
  --serial 941322072692
```

This opens 1280x720 BGR and 848x480 Z16 streams, aligns depth to color, and
reports the aligned size, depth scale, color intrinsics, frame timestamps,
center-pixel depth and the deprojected 3D point. Depth and XYZ use meters.

Optional GUI preview and interactive test capture:

```bash
python 01_realsense_connection/scripts/01_preview_color_depth.py
python 01_realsense_connection/scripts/02_capture_test_images.py
```

## Stage 02: real-time YOLO

The stage expects the exact Ultralytics segmentation base model
`02_yolo_realtime/models/yolo26s-seg.pt`. Ultralytics 8.4.105 downloads that
asset automatically from its release assets:

```bash
python 02_yolo_realtime/scripts/01_download_model.py
python 02_yolo_realtime/scripts/02_realsense_yolo_live.py \
  --weights 02_yolo_realtime/models/yolo26s-seg.pt \
  --serial 941322072692
```

The script chooses CUDA device `0` when `torch.cuda.is_available()` is true and
otherwise falls back to CPU. The base COCO model is suitable for pipeline
validation but does not contain a mushroom class.

## Stage 03: dataset collection

The capture configuration is
`03_dataset_collection/config/capture_config.json`. Set its `serial_number` to
the target D435i or to an empty string to select any device. Paths are built
with `pathlib` and are Linux-compatible.

```bash
python 03_dataset_collection/scripts/01_collect_rgbd_session.py \
  --session ubuntu_smoke \
  --condition validation \
  --notes 'one bounded Ubuntu capture' \
  --headless-captures 1
```

Omit `--headless-captures` for the interactive GUI (`S` saves and `Q` exits).
Each group contains JPEG RGB, uint16 PNG aligned depth, a depth visualization and JSON metadata.
Metadata includes a timezone-aware capture time, both RealSense frame numbers
and timestamps, depth scale, aligned intrinsics, relative POSIX paths and image
quality fields. Inspect and rebuild the global manifest with:

```bash
python 03_dataset_collection/scripts/02_inspect_session.py ubuntu_smoke
python 03_dataset_collection/scripts/03_build_dataset_manifest.py
```

## Stage 04: annotation dataset

CVAT does not need to run locally. Export Ultralytics YOLO Segmentation labels
from CVAT, then import the ZIP while pairing labels with the stage 03 RGB files:

```bash
python 04_annotation_dataset/scripts/01_import_cvat_yolo_seg.py \
  /path/to/cvat-yolo-seg.zip \
  --session-directory 03_dataset_collection/data/sessions/ubuntu_smoke \
  --dataset-name ubuntu_smoke

python 04_annotation_dataset/scripts/02_visualize_labels.py \
  --dataset-name ubuntu_smoke --count 5
python 04_annotation_dataset/scripts/03_make_pilot_split.py \
  --dataset-name ubuntu_smoke
```

The resulting Ultralytics layout is `images/{train,val,test}` paired with
`labels/{train,val,test}` and a dataset YAML. Empty label files represent
explicit background examples. A single-session random split proves the pipeline
but not deployment generalization.

## Stage 05: training smoke test

Stage 05 expects dataset images and labels under
`04_annotation_dataset/datasets/<dataset-name>`. Runtime YAML files containing
an absolute local dataset path are generated automatically and ignored by Git.

Readiness check:

```bash
python 05_model_training/scripts/00_check_training_ready.py \
  --dataset-name mushroom_formal_v2
```

Bounded CUDA smoke training for the 8 GB RTX 4060 Laptop GPU:

```bash
python 05_model_training/scripts/02_train_gpu.py \
  --model 02_yolo_realtime/models/yolo26s-seg.pt \
  --dataset-name mushroom_formal_v2 \
  --epochs 1 --imgsz 320 --batch 1 --device 0 --workers 0 \
  --name ubuntu_gpu_smoke
```

This is only a pipeline smoke test. Use a reviewed dataset, an appropriate batch
size and a longer run for a deployable model.

## Stage 06: depth localization

The high-priority live pipeline is:

```text
aligned D435i RGB -> YOLO instance mask -> robust inner-mask depth
-> local plane fit -> mask-center ray/plane intersection -> camera XYZ
```

Run it with trained mushroom segmentation weights:

```bash
python 06_depth_localization/scripts/02_realsense_live_measure.py \
  --weights /path/to/mushroom-best.pt \
  --device 0 --serial 941322072692 \
  --max-frames 10 --no-display
```

Saved-session validation is available with:

```bash
python 06_depth_localization/scripts/00_check_rgbd_pairs.py SESSION_NAME
python 06_depth_localization/scripts/01_measure_saved_rgbd.py SESSION_NAME \
  --weights /path/to/mushroom-best.pt --device 0 --max-images 1
```

Internal geometry fields such as `center_xyz_m`, `center_z_m` and `diameter_m`
are meters. The robot TCP response converts XYZ to `position_mm`. Coordinates
are RealSense color optical camera coordinates: +X right in the image, +Y down,
and +Z forward from the camera. They are not robot-base coordinates; hand-eye
calibration and a camera-to-base transform remain external requirements.

## Vision service

The process exposes two different protocols:

- TCP port 9000: newline-delimited Vision Gateway Protocol v1. One
  `capture_request` produces one `target_detection`, `no_target`, or `error`.
- HTTP port 9100: `GET /health` and MJPEG `GET /video`. There is no HTTP
  inference endpoint.

Start the service with trained weights:

```bash
python 06_depth_localization/scripts/03_vision_tcp_server.py \
  --weights /path/to/mushroom-best.pt \
  --device 0 --serial 941322072692 \
  --host 0.0.0.0 --port 9000 \
  --stream-host 0.0.0.0 --stream-port 9100 \
  --log-detections
```

Validate locally:

```bash
curl --fail http://127.0.0.1:9100/health
python 06_depth_localization/vision_interface_kit/mock_robot_client.py \
  --host 127.0.0.1 --port 9000 --timeout 10
```

`/video` is an unauthenticated debug stream. Bind it to `127.0.0.1` unless the
local network is trusted. Startup fails clearly when weights/configuration are
missing or the requested D435i cannot be opened. Per-request camera and
inference failures become protocol `CAMERA_UNAVAILABLE` and `INFERENCE_FAILED`
errors; responses are not fabricated.

For infrastructure-only testing, the base `yolo26s-seg.pt` can be passed
explicitly. That substitution does not validate mushroom recognition.

## Frontend

Vite 7 requires Node `^20.19.0` or `>=22.12.0`; Node 22 LTS is preferred.
Copy the environment template and set addresses for the deployment network:

```bash
cd 07_web_frontend
cp .env.example .env.local
```

`VITE_API_BASE_URL` points to the robot HTTP backend on port 8000.
`VITE_VISION_STREAM_BASE_URL` points to the vision HTTP service on port 9100.
For a remote robot/vision host, edit `.env.local`; do not change application
source code or commit machine-specific addresses.

```bash
node --version
npm install
npm run test
npm run build
npm run dev
```

The frontend calls robot `/api/...` JSON endpoints, polls vision `/health`, and
embeds vision `/video`. The robot backend must allow the browser origin via
CORS. The vision HTTP service already sends permissive CORS headers.

## Configuration and entry points

Repository configuration files are:

- `environment-ubuntu.yml`, `requirements-ubuntu.txt`
- stage 01/02 requirements and the historical stage 02 CPU environment snapshot
- `03_dataset_collection/config/capture_config.json`
- stage 04 dataset YAML files (data layout only; checked-in images are omitted)
- `05_model_training/config/pilot_augmentation.json`
- `06_depth_localization/config/geometry_config.json`
- `07_web_frontend/package.json`, lock file and `.env.example`

All numbered Python files in each stage's `scripts` directory are command-line
entry points except `training_common.py` and `geometry_measurement.py`, which are
shared modules. `03_vision_tcp_server.py` is both the vision TCP and HTTP launch
entry point. The frontend entry point is `npm run dev` or `npm run build`.

## Troubleshooting

- `could not initialize udev monitor` in a restricted container means the
  process lacks host USB/udev access; run on the host. On the host, check USB
  data connectivity and permissions before changing drivers.
- `No RealSense device found` or `failed to start ... RealSense` often means
  another process owns the camera, the serial is wrong, or the device is on a
  USB 2 cable/port. Use `--serial=` or an empty config serial to select any.
- A missing `yolo26s-seg.pt` is resolved by the stage 02 download command.
  A missing trained `best.pt` requires a training artifact; the server will not
  silently fall back to a base model.
- If CUDA is unexpectedly unavailable, compare `nvidia-smi` with
  `torch.__version__`, `torch.version.cuda` and `torch.cuda.is_available()`.
  Do not replace the driver or wheel until the mismatch is demonstrated.
- OpenCV GUI errors do not affect headless commands. Use the headless stage 01
  validator and stage 06 `--no-display` option over SSH.
- Port conflicts can be checked with `ss -ltnp | rg ':(8000|9000|9100|5173)'`.
- `stream_ready: false` means no MJPEG frame has been published yet. Connecting
  `/video` causes continuous inference and frame publication.
- Frontend `OFFLINE` usually means an incorrect `.env.local`, missing CORS, or
  an unreachable robot/vision host. Vite environment changes require a restart.
