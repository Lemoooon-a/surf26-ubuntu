# 第六步：目标表面距离、三维定位和最长直径

本模块读取现有 RGB-D 采集数据和训练好的实例分割模型，对每个目标输出：

- 掩膜内最小、最大、平均、中位和截断平均深度
- 候选吸取中心像素
- 局部表面中心的相机坐标 `(X, Y, Z)`
- 局部平面法向量、拟合内点率和 RMSE
- 投影到局部平面后的最长直径
- 深度覆盖率和测量状态

本模块不会修改或复制第一版数据集。

## 1. 当前算法

```text
RGB
→ YOLO实例掩膜
→ 掩膜向内收缩，排除深度边缘污染
→ 在中心区域提取有效三维点
→ RANSAC + SVD拟合局部表面
→ 中心像素射线与平面求交，得到XYZ
→ 掩膜轮廓射线与平面求交
→ 在平面内计算最长直径
```

最大深度和普通平均深度会写入报告，但机器人抓取不直接使用最大深度。主要抓取距离是局部平面中心 `center_z_m`；平面无法可靠拟合时，结果会明确返回失败或低置信度。

## 2. 检查现有 RGB-D 数据

在项目根目录运行：

```powershell
conda activate surf26-vision
cd D:\AASchool\SURF_26
python .\06_depth_localization\scripts\00_check_rgbd_pairs.py tray01_normal_light01
```

检查内容包括：

- RGB 与原始深度是否存在
- RGB 与对齐深度尺寸是否一致
- 深度是否为 `uint16`
- 深度尺度是否存在
- 对齐深度相机内参是否完整

## 3. 测量一张保存的 RGB-D

```powershell
python .\06_depth_localization\scripts\01_measure_saved_rgbd.py tray01_normal_light01 --stem tray01_normal_light01_000001
```

默认使用正式 V2 权重路径（权重文件不随 Git 仓库提供）：

```text
05_model_training/runs/mushroom_formal_v2_20260809/weights/best.pt
```

自定义权重：

```powershell
python .\06_depth_localization\scripts\01_measure_saved_rgbd.py tray01_normal_light01 --stem tray01_normal_light01_000001 --weights "D:\path\to\best.pt"
```

## 4. 先批量测试少量图像

```powershell
python .\06_depth_localization\scripts\01_measure_saved_rgbd.py tray01_normal_light01 --max-images 5
```

## 5. 处理完整会话

```powershell
python .\06_depth_localization\scripts\01_measure_saved_rgbd.py tray01_normal_light01
```

本地 CPU 处理 100 张图需要一定时间。学校 GPU 环境可以使用：

```bash
python 06_depth_localization/scripts/01_measure_saved_rgbd.py tray01_normal_light01 --device 0
```

## 6. 输出目录

每次运行生成独立目录，不覆盖以前结果：

```text
06_depth_localization\outputs
└─ tray01_normal_light01_YYYYMMDD_HHMMSS
   ├─ summary.json
   ├─ measurements
   │  └─ 每张图的详细JSON
   └─ visualizations
      └─ RGB测量结果与深度预览拼接图
```

每个实例的关键字段：

```text
measurement.status
measurement.valid_depth_ratio
measurement.depth_statistics.median_m
measurement.depth_statistics.trimmed_mean_m
measurement.surface.center_xyz_m
measurement.surface.center_z_m
measurement.surface.plane_normal_toward_camera
measurement.surface.plane_inlier_ratio
measurement.surface.plane_rmse_m
measurement.diameter.diameter_m
```

RealSense 光学坐标约定：

- `+X`：图像右方
- `+Y`：图像下方
- `+Z`：相机前方

这些是相机坐标，不是机器人基座坐标。后续还需要手眼标定和坐标变换。

## 7. 状态解释

| 状态 | 含义 |
|---|---|
| `OK` | 深度和平面质量达到当前阈值 |
| `LOW_CONFIDENCE` | 已输出测量值，但深度覆盖或平面质量不足 |
| `INSUFFICIENT_VALID_DEPTH` | 掩膜内有效深度点太少 |
| `PLANE_FIT_FAILED` | 无法拟合局部表面 |
| `GEOMETRY_FAILED` | 射线交点或直径计算失败 |

`LOW_CONFIDENCE` 和失败状态不能直接发送机器人执行抓取。

## 8. 重要限制

- 当前最长直径是目标轮廓投影到局部表面后的平面直径，适合估算菌盖平面尺寸，不是弯曲表面的弧长。
- D435I 轮廓处容易混入背景深度，因此平面使用向内收缩的中心区域拟合。
- 当前第一版模型主要在单一会话、模拟白色目标上训练，几何程序可以验证，但不能代表真实蘑菇精度。
- 必须使用游标卡尺或已知尺寸目标验证误差。
- 实时版本应在离线测量通过后再实现。

## 9. RealSense 实时测量

连接 RealSense，关闭 RealSense Viewer 和其他占用相机的程序：

```powershell
python .\06_depth_localization\scripts\02_realsense_live_measure.py
```

实时 RGB 画面会显示：

- YOLO 实例掩膜和置信度
- 候选表面中心红点
- 三维最长直径青线
- 相机坐标 `XYZ`
- 候选抓取中心的局部平面深度
- 最长直径 `D`

正常目标的简化输出格式为：

```text
#1 conf=0.93 XYZ=(+0.006,+0.014,0.253)m depth=0.253m D=44.1mm
```

其中 `depth` 使用候选抓取中心局部平面的 `Z`，与 XYZ 中第三个数值来自同一个三维点。中位、平均、最大深度仍在程序内部和 JSONL 中保留，用于质量判断，但不再占用实时画面。

低质量或几何计算失败的实例只显示 `INVALID`，不会向实时界面输出可能误导机器人执行的坐标和直径。

终端默认每 5 个处理帧输出一次结构化测量摘要。每帧的实例编号只是当前帧内编号，不是跨帧稳定跟踪 ID。

降低置信度阈值：

```powershell
python .\06_depth_localization\scripts\02_realsense_live_measure.py --conf 0.30
```

把每一帧结果保存成 JSON Lines：

```powershell
python .\06_depth_localization\scripts\02_realsense_live_measure.py --jsonl ".\06_depth_localization\outputs\live_measurements.jsonl"
```

自动测试 10 个处理帧后退出，不打开窗口：

```powershell
python .\06_depth_localization\scripts\02_realsense_live_measure.py --max-frames 10 --no-display
```

本地 CPU 的实时速度主要受 YOLO 实例分割推理限制。几何测量会增加少量耗时，但不会改变模型识别精度。机器人正式使用前还需要增加：

- 跨帧目标跟踪
- XYZ 和直径的时间滤波
- 连续多帧质量确认
- 相机坐标到机器人基座坐标的手眼标定变换
- 抓取允许条件和拒绝条件

## 10. Vision TCP Server

`03_vision_tcp_server.py` 将上述 RealSense、YOLO 实例分割和三维定位流程封装为
Vision Gateway Protocol v1 TCP Server。模型和相机只在启动时初始化一次；每个 TCP
连接接收一次 `capture_request`，现场采集并处理一帧，然后返回一次响应并关闭连接。
同一进程还默认在 `9100` 端口提供 MJPEG 网页视频流：`/video` 是上下拼接的
YOLO 彩色识别画面和对齐深度图，`/health` 用于检查视频服务状态。只有网页客户端连接
`/video` 或启用 `--display` 时才会持续推理；机器人 TCP 请求仍然可以随时使用。

在项目根目录启动服务：

```powershell
& .\02_yolo_realtime\.venv\Scripts\python.exe `
  .\06_depth_localization\scripts\03_vision_tcp_server.py `
  --host 0.0.0.0 `
  --port 9000 `
  --min-diameter-mm 42 `
  --max-diameter-mm 52
```

启动后可直接访问：

- 本机视频流：`http://127.0.0.1:9100/video`
- 健康检查：`http://127.0.0.1:9100/health`

视频流为未鉴权的调试接口，因此默认只监听本机 `127.0.0.1:9100`。可使用
`--stream-host`、`--stream-port` 和 `--stream-jpeg-quality` 修改；使用
`--no-stream` 可完全关闭 HTTP 视频服务。只有明确允许同一热点内其他设备查看实时画面时，
才使用 `--stream-host 0.0.0.0`，并通过 `http://172.20.10.10:9100/video` 访问。

默认使用正式 V2 模型、序列号 `941322072692` 的 RealSense 和置信度阈值 `0.5`。
允许任意已连接的 RealSense：

```powershell
& .\02_yolo_realtime\.venv\Scripts\python.exe `
  .\06_depth_localization\scripts\03_vision_tcp_server.py `
  --serial=
```

TCP Server 会按几何模块测得的菌盖三维最长平面直径筛选并分类目标。使用
`--min-diameter-mm` 设置可返回的最小直径，使用 `--normal-max-diameter-mm`
设置普通尺寸上限。为兼容以前的启动命令，`--max-diameter-mm` 仍可作为
`--normal-max-diameter-mm` 的别名。当前项目规格默认为 `42-52 mm`：

```powershell
& .\02_yolo_realtime\.venv\Scripts\python.exe `
  .\06_depth_localization\scripts\03_vision_tcp_server.py `
  --host 0.0.0.0 `
  --port 9000 `
  --min-diameter-mm 42 `
  --normal-max-diameter-mm 52
```

新版 Vision Gateway Protocol v1 的尺寸规则为：

- `D < 42 mm`：不进入候选集合；只有过小目标时返回
  `no_target/below_minimum_size`；
- `42 mm <= D <= 52 mm`：返回 `target_detection`，并包含
  `size_class: "normal"`；
- `D > 52 mm`：仍进入候选集合并返回 `target_detection`，同时包含
  `size_class: "oversized"`。

普通和过大目标使用同一个候选集合，继续按置信度优先、同置信度时距离更近优先的
规则选择。后端不会根据数值直径再次分类。几何有效但没有可靠直径时返回
`no_target/no_target_with_valid_diameter`。为兼容旧启动命令，程序仍接受
`--no-diameter-filter`，但新版协议要求始终拒绝过小目标，因此该选项会被忽略。
预览画面会显示 `D=... mm`，并标记
`BELOW_MINIMUM`、`NORMAL` 或 `OVERSIZED`。

合规的目标响应示例（直径数值仅显示在预览和日志，不额外加入 TCP 协议）：

```json
{
  "protocol_version": 1,
  "type": "target_detection",
  "request_id": "capture-000001",
  "frame_id": "camera_color_optical_frame",
  "timestamp": 1786060800.125,
  "target_id": null,
  "confidence": 0.95,
  "position_mm": {"x": 12.4, "y": -35.1, "z": 428.7},
  "orientation": null,
  "size_class": "normal"
}
```

在服务端持续显示实时分割画面、中心点和 XYZ，同时把接收方请求对应的完整检测结果
打印到终端：

```powershell
& .\02_yolo_realtime\.venv\Scripts\python.exe `
  .\06_depth_localization\scripts\03_vision_tcp_server.py `
  --host 0.0.0.0 `
  --port 9000 `
  --serial= `
  --display `
  --log-detections
```

预览窗口启动后会连续采集、推理和更新；TCP Server 会在每帧之间检查新连接，收到请求后
采集新帧并返回结果。按窗口中的 `Q` 或 `Esc` 只关闭连续预览，TCP 服务会继续运行；
在服务终端按 `Ctrl+C` 才会停止整个服务。
不要同时启动 `02_realsense_live_measure.py`，两个进程不能可靠地共享同一台 RealSense。

前端默认会读取 `http://当前网页主机:9100/video`。如果网页并非从视觉电脑提供，请在
前端的 `.env.local` 中明确指定视觉电脑地址，然后重新构建前端：

```text
VITE_VISION_STREAM_BASE_URL=http://172.20.10.10:9100
```

服务只返回几何测量状态为 `OK`、具有可靠直径且不低于最小尺寸的目标。存在多个普通或过大有效目标时选择置信度最高的一个；
没有检测实例时返回 `no_target/no_mushroom_detected`，只有低质量或几何失败实例时返回
`no_target/no_target_with_valid_geometry`。当前流程没有跨帧稳定跟踪，因此
`target_detection.target_id` 返回 `null`，`orientation` 也暂时返回 `null`。

启动服务后，在项目根目录用随本模块保存的新版协议客户端验收：

```powershell
python .\06_depth_localization\vision_interface_kit\mock_robot_client.py `
  --host 127.0.0.1 `
  --port 9000 `
  --timeout 10.0
```

协议测试不需要相机：

```powershell
python -m unittest discover `
  -s .\06_depth_localization\tests `
  -p "test_*.py" `
  -v
```
