# 打包(便携版)

## 构建

```bat
build.bat
```

前置:前端已构建(`web/dist`),`.venv` 依赖已装(含 `pyinstaller`)。
产物:`dist/PixelGenerator/`(绿色文件夹)与 `dist/PixelGenerator-portable.zip`,解压后运行 `PixelGenerator.exe`。

## 设计

- **torch 不入包**(CUDA 版 4.4 GB):首启动时 `server/bootstrap.py` 从 PyTorch 官方源下载 `torch-2.6.0+cu124` wheel,校验 SHA-256 后解压到 exe 同级 `runtime/`,支持断点续传;版本与 `install.bat` 一致。
- **用户数据**在 exe 同级 `data/`,更新程序时替换程序文件、保留 `data/` 与 `runtime/` 即可。
- 前端 `web/dist` 随包内置(只读);冻结模式下 `server/config.py` 自动切换路径。
- 无控制台窗口:首启动下载进度在启动页内展示;**关窗即退出**(`events.closed` 直退),窗口异常残留由看门狗兜底——`/ws/tasks` 连接全断超 15s(`server/desktop.py` WATCHDOG_TIMEOUT_S)后端自动退出,仅桌面壳模式启用(`PG_WATCHDOG_S`),开发模式不受影响。

## 运行要求(用户机)

- Windows 10/11 x64;WebView2 Runtime(Win11 内置)
- CUDA 功能需 NVIDIA 驱动;无 N 卡时 torch 仍可 CPU 运行
- 建议安装 VC++ 运行库(https://aka.ms/vs/16/release/vc_redist.x64.exe)
