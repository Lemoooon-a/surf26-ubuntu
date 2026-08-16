# 第五步：YOLO26s-seg 模型训练

本目录使用第四步整理的实例分割数据微调 `yolo26s-seg.pt`。

## 数据增强原则

增强只在训练时动态应用于训练集，不生成新的图片文件，也不作用于验证集和测试集。

当前试验配置采用保守增强：

- 轻度色相、饱和度、亮度变化。
- ±5°旋转。
- 10%平移。
- ±25%缩放。
- 50%水平翻转。
- 50%概率 Mosaic。
- 不使用垂直翻转、MixUp、CutMix和Copy-Paste。

当前不额外安装 Albumentations，也不人为加入强运动模糊。第一轮先建立基准，随后根据真实错误决定是否增加低概率模糊增强。

## 1. 训练前检查

```powershell
conda activate surf26-vision
python .\05_model_training\scripts\00_check_training_ready.py
```

必须看到 `PASSED`。

## 2. 本地 CPU 流程测试

```powershell
python .\05_model_training\scripts\01_smoke_train_cpu.py --epochs 3 --imgsz 640 --batch 2
```

这一步可能较慢，只用于确认：

- 数据能够加载。
- 分割模型能够开始训练。
- 损失、验证和结果图能够生成。
- `best.pt` 能够保存。

3轮结果不是正式模型，也不用于判断准确率。

如果只想最快确认代码能运行，可先执行：

```powershell
python .\05_model_training\scripts\01_smoke_train_cpu.py --epochs 1 --imgsz 640 --batch 2
```

## 3. 学校 4060 正式试验训练

把整个 `SURF_26` 项目复制到服务器，安装兼容服务器CUDA的PyTorch和Ultralytics，然后执行：

```bash
python 05_model_training/scripts/00_check_training_ready.py
python 05_model_training/scripts/02_train_gpu.py --epochs 150 --imgsz 640 --device 0
```

程序默认让Ultralytics使用约60%的GPU显存自动选择批量大小。若自动批量不适合服务器，可显式设置整数：

```bash
python 05_model_training/scripts/02_train_gpu.py --epochs 150 --imgsz 640 --batch 8 --device 0
```

## 4. 测试模型

将下面路径替换为实际训练结果：

```powershell
python .\05_model_training\scripts\03_evaluate_model.py ".\05_model_training\runs\RUN_NAME\weights\best.pt" --device cpu
```

重点关注实例分割的：

- Mask Precision
- Mask Recall
- Mask mAP50
- Mask mAP50-95
- 负样本误检
- 多目标是否被合并
- 边缘目标是否漏检

## 结果位置

```text
05_model_training/runs/<run_name>/
├── weights/best.pt
├── weights/last.pt
├── results.csv
├── results.png
├── confusion_matrix.png
├── train_batch*.jpg
└── val_batch*_pred.jpg
```

`train_batch*.jpg`会显示实际应用后的训练增强，应检查目标是否仍然合理、掩膜是否同步变换。

## 当前数据限制

这100张图片来自同一采集会话，当前随机切分只能用于流程试验。即使验证指标很高，也不能证明模型能泛化到真实蘑菇、新托盘、新光照或机器人运动环境。正式模型必须补充多个独立采集会话，并按完整会话划分数据。
