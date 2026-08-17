# SURF_26 贡献与协作指南

## 基本原则

- `main` 分支始终保持可运行状态。
- 每项功能或修复使用独立分支。
- 修改经过测试和 Pull Request 检查后再合并。
- 不提交密码、令牌、模型权重、原始数据、虚拟环境和交付压缩包。

## 分支命名

- `feature/名称`：新增功能
- `fix/名称`：修复问题
- `docs/名称`：修改文档
- `agent/名称`：Codex 或其他自动化工具创建的分支

例如：

```text
feature/add-camera-health
fix/tcp-reconnect
docs/update-startup-guide
agent/add-collaboration-guide
```

## 开始任务

```powershell
git switch main
git pull --rebase
git switch -c feature/任务名称
```

## 检查并提交修改

```powershell
git status
git diff
git add <需要提交的文件>
git diff --cached
git commit -m "简洁描述本次修改"
git push -u origin <当前分支名>
```

## 创建 Pull Request

```powershell
gh pr create --draft --base main --fill
```

在 Pull Request 中说明修改内容、修改原因、影响范围和验证方法。检查通过后再将其标记为 Ready for review 并合并。

## 合并后清理

```powershell
git switch main
git pull --rebase
git branch -d <已经合并的分支名>
```

## 模型和大型文件

模型权重、训练结果和完整运行包通过 GitHub Release 发布，不直接提交到 Git 历史中。
