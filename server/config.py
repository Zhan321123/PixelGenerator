from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT / "data"
INDEX_DB = DATA_DIR / "index.db"  # 数据集索引库(原地索引,不复制图像)
CACHE_DIR = DATA_DIR / "cache"  # 缩略图等派生数据
CHECKPOINTS_DIR = DATA_DIR / "checkpoints"
OUTPUTS_DIR = DATA_DIR / "outputs"
WEB_DIST = ROOT / "web" / "dist"

HOST = "127.0.0.1"
PORT = 8000


def ensure_dirs() -> None:
    for d in (CACHE_DIR, CHECKPOINTS_DIR, OUTPUTS_DIR):
        d.mkdir(parents=True, exist_ok=True)
