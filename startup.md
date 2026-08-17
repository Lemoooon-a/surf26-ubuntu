# SURF_26 启动与停止

以下配置适用于当前热点网络：

- 视觉电脑：`172.20.10.10`
- 视觉 TCP：`172.20.10.10:9000`
- 视觉视频：`http://172.20.10.10:9100/video`
- 机器人后端：`http://172.20.10.3:8000`
- 网页：`http://172.20.10.10:5173`

## 1. 启动视觉服务器

连接 RealSense，并关闭其他占用相机的程序。在第一个 PowerShell 窗口运行：

```powershell
cd "C:\Users\HR.C\Desktop\Mashroom picking\SURF_26"

& .\02_yolo_realtime\.venv\Scripts\python.exe `
  .\06_depth_localization\scripts\03_vision_tcp_server.py `
  --host 0.0.0.0 `
  --port 9000 `
  --stream-host 0.0.0.0 `
  --stream-port 9100 `
  --serial= `
  --min-diameter-mm 42 `
  --normal-max-diameter-mm 52 `
  --log-detections
```

尺寸规则：小于 42 mm 不返回，42–52 mm 返回 `normal`，大于 52 mm 返回
`oversized`。普通和过大目标使用同一个候选排序规则。

## 2. 启动网页

在第二个 PowerShell 窗口运行：

```powershell
cd "C:\Users\HR.C\Desktop\Mashroom picking\SURF_26"
& .\07_web_frontend\start_web.ps1
```

浏览器打开：

```text
http://172.20.10.10:5173
```

网页构建时使用 `07_web_frontend/.env.local` 中的地址；仓库提供的
`.env.example` 是共同开发者的配置模板。

## 3. 停止

分别切换到视觉服务器和网页所在的 PowerShell 窗口，按：

```text
Ctrl+C
```

两个服务需要分别停止。关闭网页浏览器不会停止视觉服务器或网页服务。
