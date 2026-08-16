# SURF_26 蘑菇视觉系统第一版完整说明

> 版本：V1  
> 整理日期：2026-07-27  
> 项目目录：`D:\AASchool\SURF_26`  
> 当前目标：完成蘑菇实例分割基线，并为后续 RealSense 三维定位建立完整的数据与程序基础。

---

## 1. 第一版完成了什么

本项目的最终视觉任务分为两个模块：

### 模块一：实例识别

输入：

- RealSense 的 RGB 彩色图像

输出：

- 每个蘑菇的实例掩膜
- 类别名称
- 置信度
- 掩膜对应的像素位置

当前状态：**第一版已经跑通**。

### 模块二：三维定位

输入：

- 模块一输出的实例掩膜
- 与 RGB 对齐的 RealSense 深度图
- RealSense 相机内参

计划输出：

- 每个目标的代表像素点 `(u, v)`
- 深度 `Z`
- RealSense 相机坐标系下的位置 `(X, Y, Z)`
- 深度是否有效、目标是否适合继续采摘等状态

当前状态：**已完成 RGB-D 对齐采集和深度数据保存，但尚未完成正式的 XYZ 定位程序**。

整体数据流如下：

```mermaid
flowchart LR
    A["RealSense D435I"] --> B["RGB 彩色图"]
    A --> C["对齐到 RGB 的深度图"]
    B --> D["YOLO 实例分割"]
    D --> E["实例掩膜、置信度、像素位置"]
    E --> F["掩膜内选点与深度统计"]
    C --> F
    F --> G["相机坐标 X、Y、Z"]
```

其中，`B → D → E` 已经完成第一版；`E + C → F → G` 是下一阶段。

---

## 2. 当前硬件和软件环境

### 2.1 RealSense

- 型号：Intel RealSense D435I
- 序列号：`941322072692`
- 产品线：D400
- 固件版本：`5.17.0.10`
- USB 类型：USB 3.2

USB 3.2 连接状态正常，能够同时传输 RGB、深度和 IMU 数据。

### 2.2 本地电脑环境

- 操作系统：Windows
- Conda 环境：`surf26-vision`
- Python：3.11.15
- Ultralytics：8.4.105
- PyTorch：2.13.0+cpu
- OpenCV：5.0.0
- NumPy：2.4.4
- pyrealsense2：2.58.3.10794
- 本地计算设备：CPU

本机没有启用 CUDA，因此本地适合做：

- 程序开发和调试
- 数据采集
- 标注检查
- 小规模训练和流程验证
- 使用训练好的小模型进行低帧率测试

学校的 RTX 4060 服务器适合正式训练和重复实验。

---

## 3. 项目目录结构

```text
D:\AASchool\SURF_26
├─ 01_realsense_connection
│  └─ scripts
│     ├─ 00_check_device.py
│     ├─ 01_preview_color_depth.py
│     └─ 02_capture_test_images.py
│
├─ 02_yolo_realtime
│  ├─ models
│  │  └─ yolo26s-seg.pt
│  └─ scripts
│     ├─ 00_check_environment.py
│     ├─ 01_download_model.py
│     └─ 02_realsense_yolo_live.py
│
├─ 03_dataset_collection
│  ├─ config
│  │  └─ capture_config.json
│  ├─ data
│  └─ scripts
│     ├─ 01_collect_rgbd_session.py
│     ├─ 02_inspect_session.py
│     └─ 03_build_dataset_manifest.py
│
├─ 04_annotation_dataset
│  ├─ incoming
│  ├─ datasets
│  │  └─ mushroom_pilot_v1
│  ├─ reports
│  └─ scripts
│     ├─ 01_import_cvat_yolo_seg.py
│     ├─ 02_visualize_labels.py
│     └─ 03_make_pilot_split.py
│
├─ 05_model_training
│  ├─ config
│  │  ├─ pilot_augmentation.json
│  │  └─ runtime_mushroom_pilot.yaml
│  ├─ runs
│  └─ scripts
│     ├─ 00_check_training_ready.py
│     ├─ 01_smoke_train_cpu.py
│     ├─ 02_train_gpu.py
│     ├─ 03_evaluate_model.py
│     └─ training_common.py
│
└─ 06_depth_localization
```

目录按照“大步骤一个文件夹”的方式组织。后续优化应继续保留这个结构，不要把采集、训练和定位代码混在一起。

---

## 4. 每次开始工作前

打开 Anaconda PowerShell Prompt 或已经正确配置 Conda 的 VS Code 终端，然后执行：

```powershell
cd D:\AASchool\SURF_26
conda activate surf26-vision
```

检查当前解释器：

```powershell
python -c "import sys; print(sys.executable); print(sys.version)"
```

正确结果中的解释器应当是：

```text
D:\APP\APPanaconda\APPanaconda\envs\surf26-vision\python.exe
```

不要只根据终端左侧显示的 `(surf26-vision)` 判断环境是否正确，必须同时检查 `sys.executable`。

检查整个视觉环境：

```powershell
python .\02_yolo_realtime\scripts\00_check_environment.py
```

正常情况下应识别到：

- Python 3.11
- PyTorch 和 Ultralytics
- RealSense D435I
- USB 3.x

---

## 5. 步骤一：连接和检查 RealSense

将 D435I 使用 USB 3.x 数据线接到电脑的 USB 3.x 接口。不要通过低速 USB 2.0 集线器连接。

### 5.1 检查设备

```powershell
python .\01_realsense_connection\scripts\00_check_device.py
```

重点检查：

- 名称是否为 `RealSense D435I`
- 序列号是否正确
- USB 类型是否为 3.x

### 5.2 预览 RGB 和对齐深度

```powershell
python .\01_realsense_connection\scripts\01_preview_color_depth.py
```

窗口左侧是 RGB，右侧是经过伪彩色显示的对齐深度。

需要注意：

- 右侧不是普通照片，而是深度的可视化结果。
- 颜色只是为了便于人眼观察，不是训练输入。
- 黑色通常表示深度为 0、超出设置的显示范围、反光或立体匹配失败。
- 画面中心深度为 0，不一定是相机损坏；可能是距离过近、表面反光、遮挡或中心区域没有有效深度。
- D435I 的深度最小工作距离有限，距离过近时 RGB 正常但深度可能无效。

### 5.3 测试保存 RGB-D

```powershell
python .\01_realsense_connection\scripts\02_capture_test_images.py
```

测试脚本用来确认：

- RGB 可以保存
- 原始深度可以保存
- 深度可视化可以保存
- RGB 与深度已经对齐

---

## 6. 步骤二：YOLO 与 RealSense 实时连接

### 6.1 下载或检查基础分割模型

```powershell
python .\02_yolo_realtime\scripts\01_download_model.py
```

第一版采用 YOLO26s-seg 作为实例分割模型。这里的预训练模型只能识别其原始数据集中的通用类别，不能直接可靠识别项目中的蘑菇；它的作用是验证 RealSense、YOLO 和实时显示链路。

### 6.2 使用通用模型测试实时链路

```powershell
python .\02_yolo_realtime\scripts\02_realsense_yolo_live.py
```

如果本地显示很卡，主要原因通常是：

- 当前 PyTorch 是 CPU 版本
- 实例分割比目标检测计算量更大
- 同时在处理 RGB、深度对齐、模型推理、掩膜绘制和双画面显示
- 输入图像和显示窗口较大

这不会说明模型训练失败。它说明当前电脑上的实时推理速度有限。训练质量和实时速度是两个不同问题。

---

## 7. 步骤三：采集 RGB-D 数据集

### 7.1 为什么同时保存 RGB 和深度

YOLO 实例分割第一版只使用 RGB 图像训练，但深度不能丢弃：

- RGB 用于标注和训练实例分割模型。
- 对齐深度用于后续计算每个蘑菇的三维位置。
- RGB 与深度必须来自同一时刻，并通过相同编号保持对应。

因此，一次采集应保存一个完整 RGB-D 数据组，而不是只保存屏幕截图。

### 7.2 开始正式采集

示例：

```powershell
python .\03_dataset_collection\scripts\01_collect_rgbd_session.py --session tray01_normal_light01 --condition normal
```

窗口按键：

| 按键 | 作用 |
|---|---|
| `S` 或空格 | 保存正样本，画面中至少有一个需要标注的蘑菇 |
| `N` | 保存负样本，画面中没有目标 |
| `A` | 开启或关闭自动采集 |
| `Q` 或 `Esc` | 正常退出 |

正样本和负样本的区别不是文件格式，而是场景内容和清单中的 `sample_type`。负样本用于减少模型把培养基、纸箱边缘、反光和其他白色物体误认为蘑菇的情况。

### 7.3 每次拍摄保存的内容

每个编号对应一组数据，主要包括：

- 干净的 RGB JPG：用于标注和训练
- 原始深度 PNG：`uint16`，用于三维计算
- 深度预览 JPG：仅用于人工检查
- 元数据 JSON：记录相机、尺寸、时间、深度尺度等信息
- 会话 manifest：记录样本类型和质量指标

训练时不要使用左右拼接的预览窗口截图，也不要使用伪彩色深度图训练当前 RGB 模型。

### 7.4 检查采集会话

```powershell
python .\03_dataset_collection\scripts\02_inspect_session.py tray01_normal_light01
```

第一版正式会话结果：

- 总数：100 组
- 正样本：92
- 负样本：8
- 清晰度最小值 / 中位数 / 最大值：57.4 / 134.8 / 253.3
- 有效深度比例最小值 / 中位数 / 最大值：3.9% / 83.0% / 91.0%
- RGB-D 文件完整性检查：通过

部分样本深度有效率较低。这些图像可能仍可用于 RGB 识别训练，但不应直接作为高质量 XYZ 定位样本。

### 7.5 建立总数据清单

```powershell
python .\03_dataset_collection\scripts\03_build_dataset_manifest.py
```

### 7.6 关于采集分辨率

第一版保存 1280×720 RGB 是合理的：

- 原始图像保存较高分辨率，可以保留小目标和边缘细节。
- 训练时由 YOLO 缩放到 `imgsz=640`。
- 原始照片分辨率和模型训练输入尺寸不是同一个概念。
- 主动降低拍摄分辨率不等于数据增强，也不会自动提高抗模糊能力。

机器人运动导致的模糊，应通过真实运动场景数据、适度的模糊增强、较短曝光、充足照明和稳定安装共同解决。

---

## 8. 步骤四：在 CVAT 中进行实例分割标注

### 8.1 上传什么

只上传干净 RGB 图像，不上传：

- 深度 PNG
- 深度伪彩色预览
- 左右拼接的程序截图
- 元数据 JSON

标注阶段可以拔下 RealSense；已经保存的数据不会受影响。

### 8.2 CVAT 任务设置

- 任务名：`mushroom_pilot_v1`
- 标注类型：实例分割
- 标签名：`mushroom`
- 主要标注工具：Polygon

`Project` 字段可以为空，或者选择已有的蘑菇项目。Task 是整个标注任务，Job 是 Task 中实际进行标注的工作单元。一般进入 Task 后打开其 Job 标注。

### 8.3 标注原则

第一版标签语义必须保持一致：

- 每个独立目标画一个独立 Polygon。
- Polygon 沿可见目标边缘绘制。
- 不要把多个蘑菇合成一个实例。
- 被遮挡时只标注可见区域，除非整个项目事先统一采用“推测完整轮廓”的规则。
- 负样本保留为空，不需要画任何 Polygon。

CVAT 的圆形工具只是几何图元，不适合直接作为 YOLO 实例分割训练标准。模型效果主要由标签语义、边界准确度、数据多样性和训练设置决定，不是因为 YOLO 版本“不能识别圆形”。

对于吸取任务，后续应进一步明确标签到底表示：

1. 整个可见蘑菇；还是
2. 可吸取的菌盖表面。

如果吸盘只接触菌盖，第二版建议把标签语义升级为“可见且可吸取的菌盖区域”，并把倒伏、严重遮挡、边缘不可吸取等情况纳入状态判断。

### 8.4 导出格式

标注完成并保存后，导出：

```text
Ultralytics YOLO Segmentation 1.0
```

第一版下载文件位置：

```text
C:\Users\ASUS\Downloads\mushroom_pilot_v1_yolo_seg.zip
```

---

## 9. 步骤五：导入、检查和划分标注数据

### 9.1 导入 CVAT 导出包

```powershell
python .\04_annotation_dataset\scripts\01_import_cvat_yolo_seg.py "C:\Users\ASUS\Downloads\mushroom_pilot_v1_yolo_seg.zip"
```

### 9.2 可视化检查标签

```powershell
python .\04_annotation_dataset\scripts\02_visualize_labels.py
```

检查重点：

- 掩膜是否沿目标边界
- 是否漏标目标
- 是否把背景画进目标
- 多个目标是否被错误合并
- 负样本是否确实没有标签

### 9.3 划分训练、验证和测试集

```powershell
python .\04_annotation_dataset\scripts\03_make_pilot_split.py
```

第一版数据统计：

- 总图像：100
- 正样本：92
- 负样本：8
- 实例总数：168

第一版随机划分：

| 子集 | 图像数 | 正样本 | 负样本 | 实例数 |
|---|---:|---:|---:|---:|
| Train | 80 | 74 | 6 | 136 |
| Validation | 10 | 9 | 1 | 15 |
| Test | 10 | 9 | 1 | 17 |

数据配置文件：

```text
D:\AASchool\SURF_26\04_annotation_dataset\datasets\mushroom_pilot_v1\mushroom_pilot.yaml
```

重要限制：这 100 张图来自同一个采集会话。随机划分后，相邻且相似的画面可能分别进入训练集和测试集，因此测试结果会偏乐观。第二版必须优先改成“按采集会话划分”。

---

## 10. 步骤六：训练模型

### 10.1 检查训练准备情况

```powershell
python .\05_model_training\scripts\00_check_training_ready.py
```

### 10.2 本地 CPU 冒烟训练

先用 1 个 epoch 验证整个训练链路：

```powershell
python .\05_model_training\scripts\01_smoke_train_cpu.py --epochs 1 --imgsz 640 --batch 2
```

1 epoch 的目标是检查：

- 数据路径正确
- 标签可以读取
- 模型能够开始训练
- 权重和结果文件能够保存

1 epoch 的指标不能代表最终模型质量。

### 10.3 本地 CPU 第一版训练

第一版使用：

```powershell
python .\05_model_training\scripts\01_smoke_train_cpu.py --epochs 50 --imgsz 640 --batch 2
```

本地 CPU 可以跑通，但耗时较长。训练过程中电脑休眠或暂停可能造成日志时间跳变，因此日志总时长不一定等于纯计算时长。

### 10.4 学校 RTX 4060 服务器正式训练

将整个 `SURF_26` 项目或至少以下内容复制到服务器：

- `04_annotation_dataset\datasets\mushroom_pilot_v1`
- `05_model_training\config`
- `05_model_training\scripts`
- 预训练权重

在服务器安装与 CUDA 匹配的 PyTorch 后执行：

```bash
cd SURF_26
python 05_model_training/scripts/00_check_training_ready.py
python 05_model_training/scripts/02_train_gpu.py --epochs 50 --imgsz 640 --device 0
```

如果显存允许，可以逐步增加 batch；不要在没有验证显存占用的情况下直接设很大。

---

## 11. 第一版数据增强

配置文件：

```text
D:\AASchool\SURF_26\05_model_training\config\pilot_augmentation.json
```

第一版采用较温和的数据增强：

| 参数 | 数值 | 含义 |
|---|---:|---|
| hsv_h | 0.01 | 小范围色调变化 |
| hsv_s | 0.35 | 饱和度变化 |
| hsv_v | 0.25 | 明暗变化 |
| degrees | 5 | 小角度旋转 |
| translate | 0.10 | 平移 |
| scale | 0.25 | 缩放 |
| shear | 0 | 不使用剪切 |
| perspective | 0 | 不使用透视变换 |
| flipud | 0 | 不上下翻转 |
| fliplr | 0.5 | 50% 概率左右翻转 |
| mosaic | 0.5 | 中等概率 Mosaic |
| mixup | 0 | 不使用 MixUp |
| cutmix | 0 | 不使用 CutMix |
| copy_paste | 0 | 不使用 Copy-Paste |

这些增强只作用于训练集，不作用于验证集和测试集。

第一版没有加入人工运动模糊。客观上，不应在仅有 100 张同会话图像时一次加入大量强增强，因为难以判断性能变化来自真实泛化还是增强副作用。第二版应进行对照实验：

1. 当前增强作为基线；
2. 加入轻微运动模糊；
3. 比较独立场景测试集上的结果。

---

## 12. 评估训练好的模型

第一版 50 epoch 最佳权重：

```text
D:\AASchool\SURF_26\05_model_training\runs\smoke_cpu_20260725_192824\weights\best.pt
```

在保留的测试集上评估：

```powershell
python .\05_model_training\scripts\03_evaluate_model.py ".\05_model_training\runs\smoke_cpu_20260725_192824\weights\best.pt" --device cpu --name v1_pilot_test
```

第一版测试结果：

| 指标 | Box | Mask |
|---|---:|---:|
| Precision | 0.997 | 0.997 |
| Recall | 1.000 | 1.000 |
| mAP50 | 0.995 | 0.995 |
| mAP50-95 | 0.847 | 0.848 |

CPU 测试推理时间约为：

- 预处理：1.4 ms/张
- 模型推理：227.9 ms/张
- 后处理：3.0 ms/张

结果目录：

```text
D:\AASchool\SURF_26\05_model_training\runs\v1_pilot_test
```

必须客观看待这些指标：

- 测试集只有 10 张图、17 个实例。
- 图像来自同一个采集会话。
- 当前目标主要是第一版模拟物体/白色球状目标，不能直接证明对真实蘑菇也有相同效果。
- 该结果说明第一版技术链路和当前小场景学习成功，不等于已经达到真实机器人部署水平。

---

## 13. 使用训练好的模型连接 RealSense

先连接 D435I，关闭可能占用相机的其他程序，然后执行：

```powershell
python .\02_yolo_realtime\scripts\02_realsense_yolo_live.py --weights ".\05_model_training\runs\smoke_cpu_20260725_192824\weights\best.pt" --imgsz 640 --conf 0.50
```

如果模型漏检较多，可以临时把置信度降低到 0.30 进行观察：

```powershell
python .\02_yolo_realtime\scripts\02_realsense_yolo_live.py --weights ".\05_model_training\runs\smoke_cpu_20260725_192824\weights\best.pt" --imgsz 640 --conf 0.30
```

降低阈值会增加检出，也可能增加误检。最终阈值应根据独立验证数据和机器人安全策略确定。

当前实时程序能够显示：

- RGB 图像
- 实例掩膜
- 置信度
- 与 RGB 对齐的深度预览

当前程序尚不能完整输出每个实例的：

- 稳健吸取点
- 掩膜内有效深度统计
- 相机坐标 `(X, Y, Z)`

这些属于 `06_depth_localization` 的下一阶段工作。

---

## 14. 常见问题

### 14.1 RealSense 找不到

依次检查：

1. USB 线是否支持数据传输；
2. 是否连接 USB 3.x 接口；
3. RealSense Viewer 是否能打开设备；
4. 是否有另一个程序正在占用相机；
5. 重新插拔相机后再运行设备检查脚本。

### 14.2 RGB 正常但深度大量为黑色

常见原因：

- 目标太近
- 表面反光或纹理不足
- 红外投射被强光干扰
- 遮挡造成左右红外相机不可同时观察
- 超出深度显示范围

需要检查原始深度，而不是只根据伪彩色预览判断。

### 14.3 实时画面很卡

第一版本地运行的是 CPU 推理，实例分割约 4 帧/秒量级是可以理解的。优化顺序应当是：

1. 先保证识别准确；
2. 再到目标部署电脑或 GPU 上测试；
3. 再调整模型尺寸、输入尺寸、推理后端和显示频率；
4. 最后根据机器人运动速度确定最低可接受帧率。

不要为了本地窗口更流畅，在模型尚未验证前盲目降低图像质量。

### 14.4 训练完成但实时没有目标

检查：

- `--weights` 是否指向自训练的 `best.pt`
- 当前场景是否与训练数据相似
- 置信度阈值是否过高
- 标签类别是否正确
- 是否正在测试真实蘑菇，而训练数据只是模拟目标

### 14.5 Ctrl+C 后再次采集会不会覆盖

采集脚本会根据已有文件和 manifest 继续选择下一个编号，设计目标是避免从 1 开始覆盖已有数据。每次重新开始前仍建议先运行会话检查，确认已有数据完整。

---

## 15. 第一版结论

第一版已经证明以下链路可以工作：

```text
RealSense连接
→ RGB-D同步采集
→ RGB图像上传CVAT
→ Polygon实例标注
→ YOLO分割数据导入
→ Train/Val/Test划分
→ YOLO实例分割训练
→ best.pt测试评估
→ RealSense实时分割显示
```

第一版最重要的成果不是 0.995 的单个指标，而是：

- 工程目录和环境已经建立；
- RGB 与深度可以成组保存；
- 标注、训练和评估能够复现；
- 自训练权重可以重新接回 RealSense；
- 下一步可以在不推翻前面工作的情况下扩充数据、改进标签并加入三维定位。

---

## 16. 第二版优化路线

下一版不建议只在同一批 100 张图上继续增加 epoch。优先级如下。

### 优先级 1：冻结第一版基线

保留：

- 第一版数据集
- 数据划分报告
- 增强配置
- `best.pt`
- 测试结果
- 本说明文档

新实验使用新的运行名称，不能覆盖第一版。

### 优先级 2：改进真实泛化能力

重新采集多个独立会话，每个会话至少改变一项现实条件：

- 不同日期
- 不同托盘和位置
- 不同照明
- 不同相机高度和角度
- 单个与密集目标
- 遮挡
- 倒伏目标
- 画面边缘目标
- 机器人运动造成的轻微模糊
- 无蘑菇和相似背景的负样本

训练集、验证集和测试集应按会话划分，不能把同一连续拍摄中的相邻帧随机分散到三个集合。

### 优先级 3：确定采摘语义

与机械和控制部分共同确定：

- 识别整个蘑菇还是菌盖可吸取区域；
- 倒伏蘑菇是否允许采摘；
- 严重遮挡目标是否跳过；
- 吸盘允许的菌盖尺寸、倾角和边缘距离；
- 置信度和深度有效率低于多少时拒绝动作。

### 优先级 4：实现离线三维定位

先使用已经保存的 RGB-D 数据离线实现：

1. 加载 RGB 和对应原始深度；
2. 使用 `best.pt` 得到每个实例掩膜；
3. 对掩膜做适当向内收缩，避开轮廓混合深度；
4. 在候选吸取区域内选择代表像素；
5. 去除 0 深度和离群值；
6. 使用中位数或分位数得到稳健深度；
7. 使用 RealSense 内参反投影为 `(X, Y, Z)`；
8. 输出有效像素比例、深度离散程度和定位状态；
9. 把代表点和数值画回 RGB 图用于人工检查。

### 优先级 5：再进行在线 RGB-D 联调

离线结果正确后，再把三维定位接入实时 RealSense：

```text
实时 RGB
→ 实例分割
→ 掩膜候选吸取点
→ 读取对齐深度
→ 相机坐标 XYZ
→ 连续帧稳定
→ 输出给机器人控制模块
```

### 优先级 6：GPU 训练和部署速度优化

在 RTX 4060 上比较：

- 当前模型与更小模型的精度/速度
- `imgsz=640` 与其他输入尺寸
- FP32、FP16 和后续部署后端
- 是否需要跳帧推理

速度优化必须基于机器人真实运动速度和允许延迟，而不是只追求窗口显示流畅。

---

## 17. 下一步建议

下一项具体工作建议从：

```text
06_depth_localization
```

开始，先制作“离线实例掩膜 + 原始深度 → 相机坐标 XYZ”的程序。这样既能复用当前 `best.pt` 和已经保存的 RGB-D 数据，也能在机器人尚未接入时验证三维定位逻辑。

与此同时，第一版模型应作为基线冻结；后续新增真实蘑菇、多场景数据后，再创建 V2 数据集和 V2 训练运行，不覆盖 V1。

