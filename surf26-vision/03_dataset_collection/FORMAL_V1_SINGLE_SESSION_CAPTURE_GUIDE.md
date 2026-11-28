# Formal V1 单会话正式 RGB-D 数据拍摄说明

> 日期：2026-07-31  
> 项目目录：`D:\AASchool\SURF_26`  
> 正式会话名称：`formal_v1_mixed_20260731`

本次只拍摄一个混合正式数据会话。会话中可以同时包含：

- 单个蘑菇
- 多个蘑菇
- 不同尺寸菌盖
- 不同排列和遮挡关系
- 标准俯视
- 正常距离
- 正常光照
- 正样本和负样本

当前采集代码不需要修改

---

## 1. 拍摄前准备

1. 将 RealSense D435I 连接到 USB 3.x 接口。
2. 固定相机，避免拍摄过程中支架松动。
3. 清洁 RGB 和红外镜头。
4. 关闭 RealSense Viewer 和其他占用相机的程序。
5. 打开 VS Code 终端或 Anaconda PowerShell Prompt。

进入项目并激活环境：

```powershell
cd D:\AASchool\SURF_26
conda activate surf26-vision
```

检查设备和环境：

```powershell
python .\02_yolo_realtime\scripts\00_check_environment.py
```

应当识别到：

```text
RealSense D435I
Serial: 941322072692
USB: 3.x
Environment check passed.
```

---

## 2. 开始正式拍摄

在项目根目录执行：

```powershell
python .\03_dataset_collection\scripts\01_collect_rgbd_session.py `
  --session formal_v1_mixed_20260731 `
  --condition mixed_normal `
  --notes "formal dataset with positive negative single multiple and different sizes"
```

如果不想换行，也可以执行一行命令：

```powershell
python .\03_dataset_collection\scripts\01_collect_rgbd_session.py --session formal_v1_mixed_20260731 --condition mixed_normal --notes "formal dataset with positive negative single multiple and different sizes"
```

数据保存位置：

```text
D:\AASchool\SURF_26\03_dataset_collection\data\sessions\formal_v1_mixed_20260731
```

该名称是新会话，不会覆盖以前的测试数据。

---

## 3. 拍摄按键

| 按键 | 作用 |
|---|---|
| `S` 或空格 | 保存正样本 |
| `N` | 保存负样本 |
| `A` | 开启或关闭自动保存正样本 |
| `Q` 或 `Esc` | 正常结束拍摄 |

正样本包括：

- 一个蘑菇
- 多个蘑菇
- 不同大小蘑菇
- 存在遮挡的蘑菇
- 靠近画面边缘的蘑菇

以上情况均按 `S` 或空格。

负样本表示画面中没有任何需要标注的蘑菇，按 `N`。

正式拍摄建议以手动保存为主。自动模式每隔约 2 秒保存一张正样本，如果场景没有变化，容易产生大量重复照片。

---

## 4. 建议拍摄数量

第一轮建议：

```text
正样本
负样本
总数
```

负样本建议占总数的约 15%～20%。

数量不是唯一标准，照片之间的差异更重要。不要连续保存大量几乎完全相同的画面。

但是你拍摄的时候，可能需要单个种类的，几种混合的，一个的，多个的，远距离的，近距离的，各种情况都要考虑到（但是肯定是5cm要采摘的样本要多一些）

执行规则是：
4 cm、5～6 cm、7 cm蘑菇都作为正样本；
采集时都按 S；
CVAT中全部标为同一个 mushroom；
每个菌盖分别画Polygon；
不需要标记小、中、大、成熟或是否采摘；
只有完全没有蘑菇的图片才按 N，并在CVAT中保持空白；
实际尺寸和是否采摘由后续RealSense直径计算决定
---

## 5. 正样本怎么拍

拍摄过程中逐步改变：

- 蘑菇数量
- 蘑菇在托盘中的位置
- 蘑菇之间的间距
- 蘑菇大小组合
- 遮挡关系
- 目标在画面中心、边缘和角落的位置
- 托盘相对于相机的轻微位置变化
- 相机或托盘的轻微角度变化

一个画面中有多个蘑菇时，只保存一组 RGB-D；后续在 CVAT 中把每个蘑菇分别标注为独立实例。

建议覆盖：

```text
约25%：单个目标
约50%：多个正常分离目标
约25%：密集、遮挡、边缘等困难目标
```

以上比例只用于帮助保持多样性，不要求严格计数。

---

## 6. 负样本怎么拍

负样本中不能存在需要标注的蘑菇。

优先采集可能造成误检的场景：

- 空培养基
- 空托盘或纸箱
- 托盘边缘
- 白色塑料物体
- 吸盘和机械结构
- 手套
- 线缆
- 反光区域
- 与菌盖颜色相近的物体

单纯拍摄大量空桌面价值较低。

---

## 7. 拍摄质量要求

采集窗口会显示：

```text
Sharpness
Valid depth
```

一般正常样本建议：

```text
Sharpness ≥ 80
Valid depth ≥ 60%
```

出现以下提示时需要检查画面：

```text
[CHECK BLUR]
[LOW]
```

程序目前只提示，不会阻止保存。

如果图像明显模糊、过曝、太暗，或者目标区域深度大面积无效，应调整后重新拍摄一张。

少量真实轻微模糊可以保留，但明显无法识别的图片不应作为正式训练数据。

---

## 8. 中途退出和继续拍摄

如果需要继续同一个会话，重新运行完全相同的命令：

```powershell
python .\03_dataset_collection\scripts\01_collect_rgbd_session.py --session formal_v1_mixed_20260731 --condition mixed_normal --notes "formal dataset with positive negative single multiple and different sizes"
```

程序会读取已有完整数据，并从下一个编号继续，不会从 `000001` 重新覆盖。

继续拍摄时不要改变这个会话的基本含义。如果拍摄条件发生根本变化，应创建新的会话名称。

## 9. 拍摄完成后检查

在项目根目录执行：

```powershell
python .\03_dataset_collection\scripts\02_inspect_session.py formal_v1_mixed_20260731
```

正常结果应包含：

```text
PASSED: every manifest row has a complete, readable RGB-D group.
```

同时检查：

- `Manifest captures` 是否符合预期
- 正样本和负样本数量是否合理
- `Sharpness min/median/max`
- `Valid depth min/median/max`
- 是否存在缺失或不可读取文件

检查全部采集会话总清单：

```powershell
python .\03_dataset_collection\scripts\03_build_dataset_manifest.py
```

---

## 10. 每次拍摄保存的内容

正式会话目录中包括：

```text
formal_v1_mixed_20260731
├─ rgb
├─ depth
├─ depth_visual
├─ metadata
├─ manifest.csv
└─ session.json
```

含义：

| 目录/文件 | 用途 |
|---|---|
| `rgb` | CVAT 标注和 YOLO 训练 |
| `depth` | 原始对齐深度，用于 XYZ 和直径计算 |
| `depth_visual` | 人工检查深度效果 |
| `metadata` | 相机内参、深度尺度、质量指标 |
| `manifest.csv` | 会话样本清单 |
| `session.json` | 设备和会话配置 |

不要修改或重新压缩原始 `uint16` 深度 PNG。

---

## 11. 上传 CVAT

拍摄和检查完成后，只上传：

```text
D:\AASchool\SURF_26\03_dataset_collection\data\sessions\formal_v1_mixed_20260731\rgb
```

不要上传：

- `depth`
- `depth_visual`
- `metadata`
- 左右拼接的程序预览截图

CVAT 标注规则：

- 每个独立蘑菇分别画一个 Polygon
- 使用统一类别名称
- 正样本中不能漏标
- 负样本保持空白
- 掩膜沿实际可见菌盖边缘绘制

---

## 12. 本次拍摄完成标准

完成拍摄前确认：

- [ ] 使用新的正式会话名称
- [ ] RGB 和对齐深度均正常
- [ ] 正样本约 160～240 张
- [ ] 负样本约 30～60 张
- [ ] 单个和多个目标均有覆盖
- [ ] 不同尺寸目标均有覆盖
- [ ] 存在少量遮挡、密集和边缘目标
- [ ] 没有大量连续重复图片
- [ ] 会话检查结果为 `PASSED`
- [ ] 原始 RGB-D 数据已经备份

本次单会话数据可以用于第一轮正式训练，但同一会话内部随机划分得到的测试指标不能代表不同日期、托盘和光照条件下的最终泛化能力。

每次流程：
python .\03_dataset_collection\scripts\02_inspect_session.py tray01_normal_light01

python .\03_dataset_collection\scripts\01_collect_rgbd_session.py --session tray01_normal_light01 --condition normal

| 类型 | 新增数量 | 内容 |
|---|---:|---|
  ss
| 多个分离目标 | 30 | 每张 2～5 个、改变间距和排列 |
| 困难正样本 | 25 | 接触、遮挡、密集、部分出画 |
| 负样本 | 30 | 空培养基、白色物体、手套、线缆、反光、托盘边缘 |
| 合计 | 100 | 70 正样本 + 30 负样本 |