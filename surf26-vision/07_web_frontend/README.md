# SURF_26 网页控制台

Ubuntu 22.04 部署优先使用 Node.js 22 LTS。Vite 要求 Node `^20.19.0` 或
`>=22.12.0`。

本目录是可维护的完整网页源码。当前构建配置为：

- 机器人后端：由 `VITE_API_BASE_URL` 配置，端口通常为 `8000`
- 视觉视频与健康检查：由 `VITE_VISION_STREAM_BASE_URL` 配置，端口通常为 `9100`
- 网页默认端口：`5173`

视觉区域会持续显示 `/video` 的 RGB 识别画面和对齐深度画面，并通过 `/health`
显示视觉服务器是 `LIVE`、`READY` 还是 `OFFLINE`。网页中的尺寸图例与新版协议一致：

- 小于 42 mm：不返回控制端；
- 42–52 mm：`size_class=normal`；
- 大于 52 mm：`size_class=oversized`。

## 预设位置与抓取操作

- 选择位置编号：只更新网页选择，不会运动；
- `Execute Position N`：只调用一次预设位置移动接口；
- `Pick One at Position N`：只调用一次 `pick-one`，最多处理一个目标，不自动重试；
- `Pick All at Position N`：重复调用 `pick-one`，每次处理一个目标，直到返回
  `no_target`、目标被拒绝、发生错误或用户按下 STOP。

## 修改配置并构建

把 `.env.example` 复制为 `.env.local`，按实际网络修改两个地址，然后运行：

```bash
cp .env.example .env.local
npm install
npm run test
npm run build
npm run dev
```

浏览器默认打开 `http://127.0.0.1:5173`。远程访问时使用运行 Vite 的主机地址。

Windows 仍可运行同样的 npm 命令；`start_web.ps1` 仅保留用于启动已有的 `dist`
构建，不是 Ubuntu 启动入口。

旧版 PowerShell 命令：

```powershell
npm install
npm run test
npm run build
```

## 启动已构建网页

在 SURF_26 项目根目录运行：

```powershell
& .\07_web_frontend\start_web.ps1
```

浏览器打开 `http://172.20.10.10:5173`。在网页终端按 `Ctrl+C` 停止。
