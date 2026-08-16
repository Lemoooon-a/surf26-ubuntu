# 第四步：标注数据整理与检查

本目录把 CVAT 导出的 `Ultralytics YOLO Segmentation` 标签与第三步保存的干净 RGB 原图配对，并在训练前检查格式、生成标签可视化和试验切分。

## 导入 CVAT 导出文件

```powershell
conda activate surf26-vision
python .\04_annotation_dataset\scripts\01_import_cvat_yolo_seg.py "C:\Users\ASUS\Downloads\mushroom_pilot_v1_yolo_seg.zip"
```

导入器会：

- 读取 `data.yaml` 中的类别。
- 检查每个多边形至少有 3 个点。
- 检查坐标为有限数且位于 `[0, 1]`。
- 检查多边形面积非零。
- 将第三步的 100 张 RGB 原图与标签配对。
- 为 CVAT 未生成标签文件的负样本创建空 TXT。
- 生成 `reports/import_report.json`。

## 生成标注预览

```powershell
python .\04_annotation_dataset\scripts\02_visualize_labels.py
```

重点查看：

```text
datasets\mushroom_pilot_v1\reports\label_contact_sheet.jpg
```

自动格式检查只能发现坐标或文件错误，不能发现漏标、错标、把两个实例合并等语义错误，因此必须人工查看预览。

## 创建第一轮试验切分

```powershell
python .\04_annotation_dataset\scripts\03_make_pilot_split.py
```

输出：

```text
datasets/mushroom_pilot_v1/
├── images/{all,train,val,test}
├── labels/{all,train,val,test}
├── reports/
└── mushroom_pilot.yaml
```

当前 100 张图片全部来自同一个采集会话。该随机切分只能用于跑通训练流程，不能用验证集成绩证明模型能够泛化到新托盘、新光照或真实机器人环境。正式数据必须增加多个独立会话并按完整会话切分。
