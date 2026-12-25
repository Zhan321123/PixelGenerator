"""图片物理存储:像素哈希内容寻址(CAS)。

像素哈希而非文件哈希:同一画面不同编码/颜色模式归一为同一 ref,天然去重。
"""
import hashlib
import io
from pathlib import Path

import numpy as np
from PIL import Image


class BadImageError(Exception):
    """无法解码或非 PNG。"""


def decode_png(data: bytes) -> Image.Image:
    try:
        img = Image.open(io.BytesIO(data), formats=["PNG"])
        img.load()
    except Exception as e:
        raise BadImageError(str(e)) from e
    return img


def pixel_ref(img: Image.Image) -> str:
    """像素内容哈希(RGBA 字节 + 尺寸),与文件编码/原始颜色模式无关。"""
    rgba = np.asarray(img.convert("RGBA"), dtype=np.uint8)
    h = hashlib.sha256()
    h.update(rgba.shape[1].to_bytes(4, "little"))  # width
    h.update(rgba.shape[0].to_bytes(4, "little"))  # height
    h.update(rgba.tobytes())
    return f"cas:{h.hexdigest()}"


def encode_png(img: Image.Image) -> bytes:
    buf = io.BytesIO()
    img.save(buf, "PNG")
    return buf.getvalue()


def store(images_dir: Path, data: bytes, ref: str) -> Path:
    """原图落盘(已存在则跳过),返回相对 images_dir 的路径。"""
    hexid = ref.removeprefix("cas:")
    rel = Path(hexid[:2]) / f"{hexid}.png"
    abs_path = images_dir / rel
    if not abs_path.exists():
        abs_path.parent.mkdir(parents=True, exist_ok=True)
        tmp = abs_path.with_suffix(".tmp")  # 临时名再替换,避免半截文件
        tmp.write_bytes(data)
        tmp.replace(abs_path)
    return rel


def remove(images_dir: Path, rel: Path) -> None:
    (images_dir / rel).unlink(missing_ok=True)
