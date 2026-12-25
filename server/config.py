import sys
from pathlib import Path

if getattr(sys, "frozen", False):
    # 便携版:数据与 exe 同级,前端资源随包内置
    ROOT = Path(sys.executable).resolve().parent
    WEB_DIST = Path(sys._MEIPASS) / "web" / "dist"
else:
    ROOT = Path(__file__).resolve().parent.parent
    WEB_DIST = ROOT / "web" / "dist"

DATA_DIR = ROOT / "data"
INDEX_DB = DATA_DIR / "index.db"  # 数据集索引库(原地索引,不复制图像)
IMAGES_DIR = DATA_DIR / "images"  # 导入图片的内容寻址存储(CAS)
TOKENIZERS_DIR = DATA_DIR / "tokenizers"  # 分词器产物(<id>.json)
CHECKPOINTS_DIR = DATA_DIR / "checkpoints"
OUTPUTS_DIR = DATA_DIR / "outputs"

HOST = "127.0.0.1"
PORT = 8000

ALL_SET_NAME = "所有图片"  # 留存集:不可删、不可训练,仅做引用留存与 GC


def ensure_dirs() -> None:
    for d in (IMAGES_DIR, TOKENIZERS_DIR, CHECKPOINTS_DIR, OUTPUTS_DIR):
        d.mkdir(parents=True, exist_ok=True)
