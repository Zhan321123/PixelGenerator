# PixelGenerator 架构

文生图(DiT)训练工作站:数据集管理 → 训练 → 出图 → 后处理。本机 NVIDIA GPU,分发给其他用户。

## 技术栈

| 层 | 选型 |
|---|---|
| 前端 | React 18 + TypeScript + Vite;shadcn/ui(Tailwind CSS v4 + lucide)+ axios + zustand + react-router(HashRouter,静态托管无需路由回退) |
| 后端 | Python 3.11+ / FastAPI / uvicorn |
| 壳 | pywebview(WebView2):窗口感 + 原生文件对话框,可降级为纯浏览器模式 |
| 训练 | PyTorch(CUDA)/ bf16 / 8GB 显存 |

shadcn/ui 组件是复制进仓库的源码(`web/src/components/ui/`),新增组件用 `npx shadcn add <name>`。

## 通信(三通道分工)

| 通道 | 用途 |
|---|---|
| HTTP `/api/*` | 业务数据(数据集、配置、出图),回环端口 |
| WebSocket `/ws/*` | 训练进度/日志推送 |
| js_api 桥 | 备用通道(原生对话框/拖拽均已改用纯 web 方案) |

主干是端口通信,浏览器模式与窗口模式零代码差异。图片网格走 HTTP(缩略图预生成 + 虚拟滚动 + 缓存头)。

## 模型方案

- 像素空间 DiT,16×16(语料原生分辨率),免 VAE
- 自训 BPE tokenizer + 小型文本编码器,与 DiT 联合训练;提示词为英文短语
- 参数预算 100~300M;组合泛化取决于语料覆盖度,标注质量是胜负手
- img_size 配置化(16/32/64 不写死):与 patch_size 派生 num_patches,尺寸相关仅 PatchEmbed / pos_embed / unpatchify 三处;一个 run 绑一种尺寸;ckpt 自描述带 img_size

## 功能域

- datasets:导入(像素画上传复制入库)/ 筛选 / 标注 / 快照 / 导出;预置语料原地索引,不复制图像
- tokenizer:训练 / 统计报告 / 版本化,绑定数据集快照
- training:参数规划(参数量估算)/ run 管理 / 断点(续训·分叉·钉选)/ 监控评估;微调=换快照+低 lr 的断点分叉
- generate:推理参数 / 断点选择 / 全参数存档
- postprocess:最近邻放大 / 调色板投影净化 / 透明清理 / 精灵表打包

详细功能设计见 [design.md](design.md)。

## 目录结构

```
server/            # FastAPI 后端
  api/             # 路由层(薄,只做参数校验与转发)
  core/            # 业务核心:model / dataset / training,不依赖 FastAPI
  config.py        # 路径与常量
  main.py          # 应用工厂,挂载路由与静态文件
  desktop.py       # pywebview 壳入口(python -m server.desktop)
  ws.py            # WebSocket
web/               # React 前端
  src/api/         # axios 实例 + 各域请求函数(业务代码不直接碰 axios)
  src/components/ui/       # shadcn 组件源码
  src/components/layout/   # 应用布局(侧栏/顶栏)
  src/lib/         # cn() 等工具
  src/pages/       # 页面
  src/stores/      # zustand stores
data/              # 应用状态(不入库):index.db / images(导入集内容寻址存储)/ cache / checkpoints / outputs / ui-state
tests/             # 测试,正式代码不得引用
docs/
install.bat        # 一键装依赖(venv + CUDA torch + npm)
dev.bat            # 开发模式:uvicorn --reload + Vite dev
start.bat          # 窗口模式(需先构建前端)
```

## 开发模式

1. `install.bat`:建 `.venv`、从官方 cu124 源装 torch、装 Python/npm 依赖
2. `dev.bat`:uvicorn(8000)+ Vite(5173,proxy `/api`、`/ws` → 8000)
3. 日常开发在浏览器(F5 + DevTools,热更新);`python -m server.desktop` 仅联调壳功能

## 分发

- 原则:冻结壳,不冻结 ML 栈——torch(~2-3GB)永不进安装包,首启一次性下载
- 现阶段:zip + `install.bat`(要求用户有 Python 3.11+)
- 后期:内嵌 embeddable Python,依赖装进应用旁 `runtime/`;PyInstaller 只冻结薄壳入口,应用代码仅几十 MB,更新只换代码

## 关键决策记录

- 不用 Electron/Tauri:复杂度在训练链路而非壳;pywebview 零额外工具链,Electron 留作分发规模化后的后路
- 自训文本编码器:窄领域英文短语场景可行,省预训练 CLIP 数百 MB 分发量
- 前端组件库 shadcn/ui + Tailwind(2026-12-23 用户指定,替换初始骨架的 AntD);axios 收敛在 api/ 层,保持可替换
- 导入即上传(2026-12-24,推翻 23 日的"禁止上传式导入"):导入图为 KB 级 PNG,端口分批传输耗时无感;入库走像素哈希内容寻址的复制存储(data/images/),重名/空名/重复图天然解决,原图可删。选目录用 `<input webkitdirectory>`,拖拽用 `webkitGetAsEntry()` 遍历,浏览器/窗口零差异;目录浏览 API、pywebview 原生对话框、拖拽私有通道(pywebviewFullPath)全部砍掉。仅预置语料(dataset/)保持原地只读索引
- 微调不做单独模块:换数据集快照 + 低 lr 的断点分叉;精选集 ≥ 几万张防过拟合(2026-12-23)
- 分辨率配置化:img_size 入模型配置,一个 run 绑一种尺寸;32/64 数据靠导入管线(2026-12-23)
