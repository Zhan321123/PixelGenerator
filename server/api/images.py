"""图片内容路由:原图按内容寻址,缓存永久有效。挂载于 /api/images。"""
import re
from pathlib import Path

from fastapi import APIRouter, HTTPException
from fastapi.responses import FileResponse

from ..config import IMAGES_DIR

router = APIRouter()

CACHE_HEADERS = {"Cache-Control": "public, max-age=31536000, immutable"}
_HEX64 = re.compile(r"[0-9a-f]{64}")


def _cas_path(ref: str) -> Path:
    if ref.startswith("preset:"):
        raise HTTPException(501, "预置语料图片暂未开放")
    hexid = ref.removeprefix("cas:")
    if not _HEX64.fullmatch(hexid):
        raise HTTPException(400, "非法图片 ref")
    return IMAGES_DIR / hexid[:2] / f"{hexid}.png"


@router.get("/{ref}")
def image(ref: str) -> FileResponse:
    path = _cas_path(ref)
    if not path.exists():
        raise HTTPException(404, "图片不存在")
    return FileResponse(path, headers=CACHE_HEADERS)
