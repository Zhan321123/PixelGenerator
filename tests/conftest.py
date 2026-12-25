"""测试公共夹具:独立临时库与目录,不碰真实 data/。"""
import io
from pathlib import Path

import numpy as np
import pytest
from PIL import Image

from server.config import ALL_SET_NAME
from server.core.dataset import sets


@pytest.fixture()
def db_path(tmp_path: Path) -> Path:
    path = tmp_path / "index.db"
    sets.init_storage(path, ALL_SET_NAME)
    return path


@pytest.fixture()
def images_dir(tmp_path: Path) -> Path:
    d = tmp_path / "images"
    d.mkdir()
    return d


def make_png(pixels: np.ndarray, mode: str = "RGBA") -> bytes:
    """从像素数组造 PNG 字节。pixels: (h, w, 4) 或 (h, w, 3)。"""
    img = Image.fromarray(pixels, mode)
    buf = io.BytesIO()
    img.save(buf, "PNG")
    return buf.getvalue()


def rgba_image(color: tuple[int, int, int, int], size: int | tuple[int, int] = 16) -> np.ndarray:
    """size: int → (size,size);(w, h) 元组 → 任意尺寸。"""
    w, h = (size, size) if isinstance(size, int) else size
    img = np.zeros((h, w, 4), dtype=np.uint8)
    img[:] = color
    return img
