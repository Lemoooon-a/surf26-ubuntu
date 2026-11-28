# 第二步：RealSense 与 YOLO26s-seg 实时结合

本步骤在本机完成以下闭环：

```text
RealSense 彩色流
    -> YOLO26s-seg 推理
    -> 实例分割结果
    -> 与对齐深度并排显示
```

本机没有 NVIDIA GPU，因此使用 CPU 版 PyTorch。本步骤只验证完整流程，不进行大规模训练。后续学校 RTX 4060 服务器使用相同代码和数据集，安装 CUDA 版 PyTorch进行正式训练。

## 目录

```text
02_yolo_realtime/
├── models/
├── output/
├── scripts/
│   ├── 00_check_environment.py
│   ├── 01_download_model.py
│   └── 02_realsense_yolo_live.py
├── environment.yml
├── requirements.txt
└── setup_local_cpu.ps1
```

## 1. 创建本机 Conda 环境

在 PowerShell 中执行：

```powershell
cd D:\AASchool\SURF_26\02_yolo_realtime
Set-ExecutionPolicy -Scope Process Bypass
.\setup_local_cpu.ps1
```

环境名称固定为：

```text
surf26-vision
```

脚本会：

1. 创建 Python 3.11 Conda 环境；
2. 安装 CPU 版 PyTorch；
3. 安装 Ultralytics、RealSense、OpenCV；
4. 保存完整依赖版本到 `requirements-lock-local-cpu.txt`。

## 2. 在 VS Code 中选择环境

1. 用 VS Code 打开 `D:\AASchool\SURF_26`。
2. 按 `Ctrl+Shift+P`。
3. 输入并选择 `Python: Select Interpreter`。
4. 选择名称包含 `surf26-vision` 的 Python。

预计解释器路径类似：

```text
D:\APP\APPanaconda\APPanaconda\envs\surf26-vision\python.exe
```

如果 VS Code 终端没有自动激活：

```powershell
conda activate surf26-vision
```

## 3. 检查环境

```powershell
python .\scripts\00_check_environment.py
```

本机显示 `CUDA available: False` 是正常的。

## 4. 下载固定模型

```powershell
python .\scripts\01_download_model.py
```

模型保存为：

```text
models/yolo26s-seg.pt
```

## 5. 运行 RealSense + YOLO

关闭其他正在占用相机的程序，然后执行：

```powershell
python .\scripts\02_realsense_yolo_live.py
```

左侧显示 YOLO 实例分割结果，右侧显示对齐深度。按 `Q` 或 `Esc` 退出。

官方预训练模型没有 `mushroom` 类别，因此当前不识别蘑菇是正常现象。可以用人、椅子、杯子等 COCO 常见类别验证分割功能。训练自定义蘑菇模型后，只需要把模型路径替换为自定义 `best.pt`。

## 本步骤验收标准

- VS Code 使用 `surf26-vision` 环境。
- 环境检测脚本能发现 D435i。
- `models/yolo26s-seg.pt` 下载成功。
- 实时程序能显示彩色分割结果和对齐深度。
- CPU 推理可以持续运行且相机不掉线。

