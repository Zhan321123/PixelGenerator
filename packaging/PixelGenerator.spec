# 便携版打包配置:torch 不打入,首启动下载(见 server/bootstrap.py)
import os

from PyInstaller.utils.hooks import collect_all, collect_submodules

ROOT = os.path.abspath(os.getcwd())

datas = [(os.path.join(ROOT, "web", "dist"), "web/dist")]
binaries = []
hiddenimports = [
    # fastapi 上传与 uvicorn[standard] 的运行时动态导入
    "multipart",
    "python_multipart",
    "httptools",
    "websockets",
    # torch 的纯 Python 依赖(torch 本体在 runtime/,依赖随包内置)
    "pickletools",  # stdlib,torch.package 引用
    "filelock",
    "fsspec",
    "networkx",
    "sympy",
    "jinja2",
    "markupsafe",
    "typing_extensions",
]
for pkg in ("webview", "clr_loader", "pythonnet", "tokenizers"):
    d, b, h = collect_all(pkg)
    datas += d
    binaries += b
    hiddenimports += h
hiddenimports += collect_submodules("uvicorn")

a = Analysis(
    [os.path.join(ROOT, "launcher.py")],
    pathex=[ROOT],
    binaries=binaries,
    datas=datas,
    hiddenimports=hiddenimports,
    excludes=["torch", "torchgen", "functorch", "torchvision", "torchaudio"],
    noarchive=False,
)
pyz = PYZ(a.pure)
exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="PixelGenerator",
    console=False,  # 无控制台:首启动进度在 pywebview 窗口内展示
)
coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    name="PixelGenerator",
)
