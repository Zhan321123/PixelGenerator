# PixelGenerator

文生图(DiT)训练工作站:数据集管理 / 训练 / 出图 / 后处理。架构见 [docs/architecture.md](docs/architecture.md),功能设计见 [docs/design.md](docs/design.md)。

## 快速开始

1. `install.bat` — 安装全部依赖(需 Python 3.11+ 与 Node 18+)
2. `dev.bat` — 开发模式:后端 :8000 + 前端 :5173,浏览器打开 http://localhost:5173
3. `start.bat` — 窗口模式(需先 `cd web && npm run build`)

测试:`pytest`
