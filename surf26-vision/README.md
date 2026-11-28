# SURF_26 蘑菇采摘视觉项目

本项目按“大步骤一个文件夹”组织。每一步能够单独测试，上一阶段验收通过后再进入下一阶段。

## 项目阶段

1. `01_realsense_connection`：连接 RealSense、读取设备信息、预览彩色/深度、保存测试照片。
2. `02_yolo_realtime`：把 RealSense 彩色画面接入 YOLO26 实例分割。
3. `03_dataset_collection`：按统一规则批量采集彩色图、原始深度和元数据。
4. `04_annotation_dataset`：标注、检查并划分训练/验证/测试集。
5. `05_model_training`：训练、验证并保存 YOLO26s-seg 模型。
6. `06_depth_localization`：用分割掩膜和 RealSense 深度计算相机坐标系 XYZ。
7. `07_web_frontend`：机器人控制网页、视觉 MJPEG 画面和尺寸分类状态。

## 当前能力

项目已包含从 RealSense 采集、YOLO 实例分割到相机坐标 XYZ 计算的完整视觉链路。
实时测量和机器人 TCP 接口的启动说明见
[`06_depth_localization/README.md`](06_depth_localization/README.md)。
网页配置、构建和启动说明见 [`07_web_frontend/README.md`](07_web_frontend/README.md)。

Ubuntu 22.04、Miniforge、NVIDIA GPU 和 RealSense D435i 的完整部署与逐阶段
验收说明见 [`UBUNTU_22_04_DEPLOYMENT.md`](UBUNTU_22_04_DEPLOYMENT.md)。

## 版本管理

视觉源码、正式分割权重和 YOLO 基础模型由工作区根目录的 Ubuntu Git 仓库一起管理。采集数据、其他训练输出以及本机环境保留在各自设备上。克隆和启动方式见 [Ubuntu 部署说明](../README.md)。
