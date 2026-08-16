# 第三步：正式 RGB-D 数据采集

本目录用于为蘑菇实例分割和三维定位采集正式数据。程序同步保存干净 RGB、对齐到 RGB 的原始深度、深度预览和元数据。

## 环境

继续使用第二步已经创建的 Conda 环境 `surf26-vision`，不再新建环境。

在 VS Code 中打开 `D:\AASchool\SURF_26`，然后在 PowerShell 终端执行：

```powershell
conda activate surf26-vision
python -c "import sys; print(sys.executable)"
```

正确解释器应为：

```text
D:\APP\APPanaconda\APPanaconda\envs\surf26-vision\python.exe
```

## 开始一个采集会话

每一种明显不同的托盘、日期、光照或相机安装状态应建立新会话。会话名称只能使用英文字母、数字、下划线和短横线。

示例：

```powershell
python .\03_dataset_collection\scripts\01_collect_rgbd_session.py --session tray01_normal_light01 --condition normal --notes "30-60cm, laboratory light"
```

窗口快捷键：

- `S` 或空格：保存有蘑菇的正样本。
- `N`：保存没有蘑菇的负样本。
- `A`：打开或关闭每 2 秒自动拍摄。默认关闭。
- `Q` 或 `Esc`：安全退出。

自动拍摄容易产生大量相邻重复图，只有在持续改变视角、距离或蘑菇布局时才使用。

## 输出结构

```text
data/sessions/tray01_normal_light01/
├── rgb/                 # 上传 CVAT 并用于 YOLO 训练
├── depth/               # uint16 原始对齐深度，供 XYZ 定位
├── depth_visual/        # 只供人眼检查，不能用于距离计算
├── metadata/            # 相机内参、深度比例、质量指标
├── manifest.csv         # 本会话逐张数据清单
└── session.json         # 会话和设备信息
```

四种文件使用同一个编号。程序重新启动同名会话时会接着最大完整编号保存，不会从头覆盖。

屏幕上的操作提示、清晰度和深度文字只画在预览副本上，`rgb` 文件夹保存的是干净的 1280×720 RGB 原图。

## 采集方法

1. 尽量先把相机安装到接近机器人最终位置。
2. 目标工作距离优先覆盖 0.30–0.60 m，同时少量覆盖预计范围边界。
3. 改变蘑菇数量、位置、旋转、遮挡、背景和光照。
4. 每次改变场景后等待画面稳定，再按 `S`。
5. 不要只对同一个静止场景连续拍几十张近乎相同的图。
6. 第一批先拍 100–200 张，用于确认标注规则和训练流程。
7. 负样本占第一批约 10%–20%，按 `N` 保存。
8. 轻微真实模糊可以保留；人眼已经无法确定边界的严重模糊不要放入正常训练集。

清晰度数值是同一相机设置下用于横向比较的提示，不是绝对合格标准。先采集一批，再根据清晰样本和模糊样本的实际分布调整配置中的阈值。

## 退出后检查

```powershell
python .\03_dataset_collection\scripts\02_inspect_session.py tray01_normal_light01
```

看到 `PASSED` 表示清单中的 RGB、深度、预览和元数据完整对应，RGB和深度尺寸一致，深度保持 `uint16`。

汇总所有会话：

```powershell
python .\03_dataset_collection\scripts\03_build_dataset_manifest.py
```

这会生成：

```text
03_dataset_collection\data\dataset_manifest.csv
```

## 上传 CVAT

只上传某些会话 `rgb` 文件夹里的 JPG。不要上传 `depth`、`depth_visual`、窗口截图或元数据。原始深度文件仍需永久保留，后续根据 YOLO 掩膜计算相机坐标 XYZ。

cd "C:\Users\HR.C\Desktop\Mashroom picking\SURF_26"
conda activate surf26-vision
python .\06_depth_localization\scripts\02_realsense_live_measure.py