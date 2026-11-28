# CVAT RGB 图片 ZIP 压缩与上传说明

> 项目目录：`D:\AASchool\SURF_26`  
> 示例正式会话：`formal_v1_mixed_20260731`

本步骤的目标是：

```text
正式会话中的RGB彩色JPG
→ 压缩为一个ZIP
→ 上传到CVAT进行实例分割标注
```

CVAT和YOLO只使用RGB图片。原始深度、深度预览和元数据继续保留在本地，不放入这个ZIP。

---

## 1. 确认RGB图片目录

示例正式会话的RGB目录是：

```text
D:\AASchool\SURF_26\03_dataset_collection\data\sessions\formal_v1_mixed_20260731\rgb
```

目录中应该包含：

```text
formal_v1_mixed_20260731_000001.jpg
formal_v1_mixed_20260731_000002.jpg
formal_v1_mixed_20260731_000003.jpg
...
```

如果实际会话名称不同，需要把后续命令中的 `formal_v1_mixed_20260731` 替换成实际会话名称。

---

## 2. 进入项目目录

打开 PowerShell 或 VS Code 终端：

```powershell
cd D:\AASchool\SURF_26
conda activate surf26-vision
```

压缩图片本身不依赖Python环境，但激活项目环境可以避免后续命令在错误目录中运行。

---

## 3. 检查RGB图片数量

执行：

```powershell
(Get-ChildItem ".\03_dataset_collection\data\sessions\formal_v1_mixed_20260731\rgb" -Filter *.jpg -File).Count
```

输出数字应与会话检查结果中的：

```text
Manifest captures
```

一致。

例如会话共采集250组数据，这里也应该输出：

```text
250
```

如果数量不一致，应先停止上传，检查会话名称、文件夹路径和采集检查结果。

---

## 4. 压缩RGB图片

执行：

```powershell
Compress-Archive `
  -Path ".\03_dataset_collection\data\sessions\formal_v1_mixed_20260731\rgb\*.jpg" `
  -DestinationPath ".\04_annotation_dataset\incoming\formal_v1_rgb.zip"
```

也可以使用一行命令：

```powershell
Compress-Archive -Path ".\03_dataset_collection\data\sessions\formal_v1_mixed_20260731\rgb\*.jpg" -DestinationPath ".\04_annotation_dataset\incoming\formal_v1_rgb.zip"
```

生成的ZIP是：

```text
D:\AASchool\SURF_26\04_annotation_dataset\incoming\formal_v1_rgb.zip
```

如果终端提示目标ZIP已经存在，不要直接覆盖一个正在使用或已经上传的文件。可以修改ZIP名称，例如：

```powershell
Compress-Archive -Path ".\03_dataset_collection\data\sessions\formal_v1_mixed_20260731\rgb\*.jpg" -DestinationPath ".\04_annotation_dataset\incoming\formal_v1_rgb_20260804.zip"
```

---

## 5. ZIP中不能包含什么

本次ZIP只应包含RGB JPG。

不要放入：

- `depth` 原始深度PNG
- `depth_visual` 深度预览
- `metadata` JSON
- `manifest.csv`
- `session.json`
- 左右拼接的程序截图

这些文件仍然保存在原始会话目录，用于后续XYZ和直径计算。

---

## 6. 检查ZIP是否生成成功

查看ZIP信息：

```powershell
Get-Item ".\04_annotation_dataset\incoming\formal_v1_rgb.zip"
```

检查ZIP内JPG数量：

```powershell
Add-Type -AssemblyName System.IO.Compression.FileSystem
$zip = [System.IO.Compression.ZipFile]::OpenRead(".\04_annotation_dataset\incoming\formal_v1_rgb.zip")
($zip.Entries | Where-Object { $_.FullName -match '\.jpg$' }).Count
$zip.Dispose()
```

这个数量也应该与采集图片总数一致。

---

## 7. 上传到CVAT

进入CVAT后：

```text
Tasks
→ 右上角“+”
→ Create a new task
```

填写：

```text
Name: mushroom_formal_v1_seg
Project: 留空
Label: mushroom
```

在文件选择区域：

```text
My computer
→ 选择ZIP文件
```

选择：

```text
D:\AASchool\SURF_26\04_annotation_dataset\incoming\formal_v1_rgb.zip
```

高级设置建议：

| 设置项 | 建议值 |
|---|---|
| Sorting method | Natural |
| Image quality | 95% |
| Overlap size | 0 |
| Segment size | 留空 |
| Start frame | 留空 |
| Stop frame | 留空 |
| Frame step | 1 |
| Consensus replicas | 0 |
| Prefer zip chunks | 开启即可 |
| Use cache | 开启即可 |

然后提交Task。

---

## 8. 上传后需要核对

CVAT完成解压和Task创建后，确认：

- CVAT中的图片总数与ZIP中的JPG数量一致；
- 第一张和最后一张图片都能打开；
- 文件顺序按编号自然排列；
- 图片是干净RGB，而不是深度预览或拼接截图；
- 标签列表中只有 `mushroom`；
- 正样本和负样本都已经上传。

如果 `Open` 按钮暂时是灰色，通常表示CVAT仍在后台解压和处理ZIP。等待处理完成并刷新Tasks页面，不要重复创建Task。

---

## 9. CVAT标注规则提醒

- 一个菌盖画一个独立Polygon；
- 所有尺寸统一标为 `mushroom`；
- 4 cm、5～6 cm和7 cm不设置不同类别；
- 负样本保持空白；
- 使用Polygon，不使用圆形近似；
- 被遮挡时只标实际可见区域；
- 多个接触菌盖不能合并成一个实例。

---

## 10. 核心命令汇总

检查原始RGB数量：

```powershell
(Get-ChildItem ".\03_dataset_collection\data\sessions\formal_v1_mixed_20260731\rgb" -Filter *.jpg -File).Count
```

压缩RGB：

```powershell
Compress-Archive -Path ".\03_dataset_collection\data\sessions\formal_v1_mixed_20260731\rgb\*.jpg" -DestinationPath ".\04_annotation_dataset\incoming\formal_v1_rgb.zip"
```

上传文件：

```text
D:\AASchool\SURF_26\04_annotation_dataset\incoming\formal_v1_rgb.zip
```

最终原则：

```text
上传CVAT：只有RGB JPG
本地保留：原始深度、深度预览、元数据和manifest
```
