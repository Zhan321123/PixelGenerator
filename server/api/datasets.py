"""图片集路由:薄层,仅参数校验与转发。挂载于 /api/image-sets。"""
from fastapi import APIRouter, File, HTTPException, Request, UploadFile
from fastapi.concurrency import run_in_threadpool
from pydantic import BaseModel, Field

from ..config import ALL_SET_NAME, IMAGES_DIR, INDEX_DB
from ..core.dataset import cleaning, sets

router = APIRouter()


def _get_or_404(set_id: int) -> dict:
    try:
        return sets.get_set(INDEX_DB, set_id)
    except sets.SetNotFoundError as e:
        raise HTTPException(404, str(e)) from e


@router.get("")
def list_sets() -> list[dict]:
    return sets.list_sets(INDEX_DB)


class CreateSetBody(BaseModel):
    name: str = Field(min_length=1, max_length=100)


@router.post("", status_code=201)
def create_set(body: CreateSetBody) -> dict:
    try:
        return sets.create_set(INDEX_DB, body.name)
    except ValueError as e:
        raise HTTPException(400, str(e)) from e


# 注意:静态路径须先于 /{set_id} 注册,否则被路径参数吞掉
@router.post("/gc", status_code=202)
def gc(request: Request) -> dict:
    task = request.app.state.task_runner.submit(
        "gc", "清理未引用图片", lambda u, _c: sets.gc(INDEX_DB, IMAGES_DIR, update=u)
    )
    return {"task_id": task.id}


@router.delete("/{set_id}", status_code=204)
def delete_set(set_id: int) -> None:
    try:
        sets.delete_set(INDEX_DB, set_id)
    except sets.SetNotFoundError as e:
        raise HTTPException(404, str(e)) from e
    except sets.SetKindError as e:
        raise HTTPException(400, str(e)) from e


@router.get("/{set_id}/items")
def list_items(set_id: int, offset: int = 0, limit: int = 50, q: str = "") -> dict:
    _get_or_404(set_id)
    limit = min(max(limit, 1), 200)
    return sets.list_items(INDEX_DB, set_id, offset, limit, q.strip()[:100])


@router.post("/{set_id}/import")
async def import_files(set_id: int, files: list[UploadFile] = File(...)) -> dict:
    st = _get_or_404(set_id)
    if st["kind"] != "normal":
        raise HTTPException(400, "仅普通图片集可导入")
    payloads = [(f.filename or "", await f.read()) for f in files]
    return await run_in_threadpool(
        sets.import_batch, INDEX_DB, IMAGES_DIR, ALL_SET_NAME, set_id, payloads
    )


class RenameBody(BaseModel):
    name: str = Field(max_length=300)


@router.patch("/{set_id}/items/{ref}", status_code=204)
def rename_item(set_id: int, ref: str, body: RenameBody) -> None:
    try:
        sets.rename_item(INDEX_DB, set_id, ref, body.name)
    except sets.SetNotFoundError as e:
        raise HTTPException(404, str(e)) from e


@router.delete("/{set_id}/items/{ref}", status_code=204)
def remove_item(set_id: int, ref: str) -> None:
    try:
        sets.remove_item(INDEX_DB, set_id, ref)
    except sets.SetNotFoundError as e:
        raise HTTPException(404, str(e)) from e


class PruneSizeBody(BaseModel):
    size: int = Field(gt=0)


@router.post("/{set_id}/prune-size")
def prune_size(set_id: int, body: PruneSizeBody) -> dict:
    """删除非特定尺寸(单条 SQL,同步返回删除数)。"""
    try:
        removed = sets.prune_by_size(INDEX_DB, set_id, body.size)
    except sets.SetNotFoundError as e:
        raise HTTPException(404, str(e)) from e
    except sets.SetKindError as e:
        raise HTTPException(400, str(e)) from e
    return {"removed": removed}


class CleanBody(BaseModel):
    rules: list[str] | None = None


@router.post("/{set_id}/clean", status_code=202)
def clean(set_id: int, body: CleanBody, request: Request) -> dict:
    st = _get_or_404(set_id)
    if st["kind"] != "normal":
        raise HTTPException(400, "仅普通图片集可清洗")
    unknown = set(body.rules or cleaning.RULES) - set(cleaning.RULES)
    if unknown:
        raise HTTPException(400, f"未知清洗规则: {sorted(unknown)}")
    task = request.app.state.task_runner.submit(
        "clean",
        f"清洗「{st['name']}」",
        lambda u, _c: cleaning.clean_set(INDEX_DB, IMAGES_DIR, set_id, body.rules, update=u),
    )
    return {"task_id": task.id}
