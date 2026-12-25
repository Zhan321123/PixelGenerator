"""首次启动引导:下载 torch(CUDA)运行库到 runtime/ 并挂载进 sys.path(仅便携版)"""
import hashlib
import importlib.util
import os
import shutil
import sys
import time
import zipfile
from collections.abc import Callable
from pathlib import Path
from urllib.request import Request, urlopen

# 与 install.bat 相同的 cu124 版本;URL 与哈希来自 download.pytorch.org/whl/cu124
_WHEEL_URL = "https://download.pytorch.org/whl/cu124/torch-2.6.0%2Bcu124-cp312-cp312-win_amd64.whl"
_WHEEL_SHA256 = "3313061c1fec4c7310cf47944e84513dcd27b6173b72a349bb7ca68d0ee6e9c0"
_WHEEL_SIZE = 2_532_302_369
_MARK = ".torch-2.6.0+cu124.ok"
_UA = "PixelGenerator-bootstrap"

# pct 0-100 为下载进度,-1 为不定进度(解压/校验等)
ProgressCB = Callable[[float, str], None]


def ensure_torch(runtime_dir: Path, on_progress: ProgressCB | None = None) -> None:
    """把 runtime_dir 挂上 sys.path;torch 缺失则下载解压后再挂载"""
    runtime_dir.mkdir(parents=True, exist_ok=True)
    sys.path.insert(0, str(runtime_dir))
    importlib.invalidate_caches()
    if (runtime_dir / _MARK).is_file() and importlib.util.find_spec("torch"):
        return
    _emit(on_progress, -1, "[首次启动] 下载 torch 运行库 (CUDA 12.4, 约 2.4 GB),仅此一次")
    wheel = _download(runtime_dir, on_progress)
    _emit(on_progress, -1, "[首次启动] 解压 torch 运行库 ...")
    _extract(wheel, runtime_dir)
    wheel.unlink()
    (runtime_dir / _MARK).write_text("ok", encoding="utf-8")
    importlib.invalidate_caches()
    import torch

    _emit(on_progress, 100, f"[首次启动] torch {torch.__version__} 就绪 (CUDA 可用: {torch.cuda.is_available()})")


def _emit(cb: ProgressCB | None, pct: float, msg: str) -> None:
    print(msg, flush=True)
    if cb:
        cb(pct, msg)


def _download(dest_dir: Path, cb: ProgressCB | None) -> Path:
    part = dest_dir / "torch.whl.part"
    pos = part.stat().st_size if part.exists() else 0
    req = Request(_WHEEL_URL, headers={"User-Agent": _UA})
    if pos:
        req.add_header("Range", f"bytes={pos}-")
        _emit(cb, -1, f"[首次启动] 断点续传,从 {pos / 1e9:.2f} GB 继续")
    with urlopen(req, timeout=60) as resp:
        resume = pos and resp.status == 206
        with open(part, "ab" if resume else "wb") as f:
            done = pos if resume else 0
            shown = 0.0
            while chunk := resp.read(1 << 20):
                f.write(chunk)
                done += len(chunk)
                if (now := time.time()) - shown > 2:
                    shown = now
                    _emit(cb, done / _WHEEL_SIZE, f"下载 torch 运行库 {done / _WHEEL_SIZE:.0%} ({done / 1e9:.2f}/{_WHEEL_SIZE / 1e9:.2f} GB)")
    if part.stat().st_size != _WHEEL_SIZE:
        raise RuntimeError(f"下载不完整: {part.stat().st_size}/{_WHEEL_SIZE} 字节,请重新启动以续传")
    _emit(cb, -1, "[首次启动] 校验 SHA-256 ...")
    digest = hashlib.sha256()
    with open(part, "rb") as f:
        while chunk := f.read(1 << 22):
            digest.update(chunk)
    if digest.hexdigest() != _WHEEL_SHA256:
        part.unlink()
        raise RuntimeError("torch 包校验失败,已删除,请重新启动下载")
    return part


def _extract(wheel: Path, dest: Path) -> None:
    # wheel 即 zip;先解压到临时目录再整体换入,避免中断留下半成品
    tmp = dest / "_extract"
    shutil.rmtree(tmp, ignore_errors=True)
    tmp.mkdir()
    with zipfile.ZipFile(wheel) as zf:
        zf.extractall(tmp)
    for child in tmp.iterdir():
        target = dest / child.name
        if child.is_dir():
            shutil.rmtree(target, ignore_errors=True)
        elif target.exists():
            target.unlink()
        os.replace(child, target)
    shutil.rmtree(tmp)
