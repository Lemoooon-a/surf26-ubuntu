# 第一步：连接和验证 RealSense

## 本步验收目标

- Windows 能识别 RealSense。
- Python 能读取设备名称、序列号、固件和 USB 类型。
- 能同时显示彩色图和深度图。
- 按 `S` 能保存彩色图、16 位原始深度图、深度可视化图和元数据。

## 1. 物理连接

1. USB-C 端插入 RealSense。
2. 蓝色 USB-A 端插入电脑的 USB 3.x 接口，接口旁通常有 `SS` 标志或蓝色塑料。
3. 暂时不要使用 USB Hub、扩展坞或延长线。
4. 等待 Windows 完成设备识别。

## 2. 创建环境

在 PowerShell 中运行：

```powershell
cd C:\Users\HR.C\Desktop\Mashroom picking\SURF_26\01_realsense_connection
Set-ExecutionPolicy -Scope Process Bypass
.\setup_env.ps1
```

该脚本会在本目录创建 `.venv`，并安装稳定版 `pyrealsense2`、OpenCV 和 NumPy。

以后每次打开新的 PowerShell，先运行：

```powershell
cd C:\Users\HR.C\Desktop\Mashroom picking\SURF_26\01_realsense_connection
.\.venv\Scripts\Activate.ps1
```

## 3. 检查设备

相机连接后运行：

```powershell
python .\scripts\00_check_device.py
```

重点检查输出中的：

- `设备名称`
- `序列号`
- `固件版本`
- `USB 类型`

USB 类型应显示 `3.x`。如果显示 `2.1`，请更换接口或线缆。

## 4. 预览彩色图和深度图

```powershell
python .\scripts\01_preview_color_depth.py
```

窗口左边是彩色图，右边是深度可视化图。画面中央会显示中心点距离。

- 按 `Q` 或 `Esc` 退出。

## 5. 保存测试照片

```powershell
python .\scripts\02_capture_test_images.py
```

- 按 `S` 保存一组数据。
- 按 `Q` 或 `Esc` 退出。

保存结果位于：

```text
output/
├── color/          彩色 JPG，后续可用于 YOLO
├── depth/          对齐后的 16 位原始深度 PNG
├── depth_visual/   仅供人查看的伪彩色深度 JPG
└── metadata/       相机内参、深度比例和帧号 JSON
```

原始深度图必须保留为 PNG，不能转换成 JPG。

## 常见问题

### 找不到设备

1. 检查 USB-C 是否完全插入相机。
2. 更换电脑上的 USB 3.x 接口。
3. 不使用 Hub 或扩展坞。
4. 关闭 RealSense Viewer 或其他可能占用相机的软件。
5. 在 Windows 设备管理器中检查相机设备。
6. 更换一根确认支持 USB 3 数据传输的线。

### 能出图但 USB 显示 2.1

通常是接口、线缆、Hub 或接触问题。USB 2 模式可能无法同时稳定运行高分辨率彩色流和深度流。

### 画面打开失败或提示设备忙

同一时刻只运行一个相机程序。先关闭 RealSense Viewer，再运行 Python 程序。

