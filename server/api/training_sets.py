"""训练集路由。挂载于 /api/training-sets。"""
from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, Field

from ..config import INDEX_DB, TOKENIZERS_DIR
from ..core.generate import service as gen_service
from ..core.training import tokenizer as tok_core
from ..core.training import trainsets

router = APIRouter()


def _or_404(set_id: int) -> dict:
    try:
        return trainsets.get_set(INDEX_DB, set_id)
    except trainsets.TrainingSetNotFoundError as e:
        raise HTTPException(404, str(e)) from e


@router.get("")
def list_sets() -> list[dict]:
    return trainsets.list_sets(INDEX_DB)


class CreateBody(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    image_set_ids: list[int] = Field(min_length=1)


@router.post("", status_code=201)
def create_set(body: CreateBody) -> dict:
    try:
        return trainsets.create_set(INDEX_DB, body.name, body.image_set_ids)
    except ValueError as e:
        raise HTTPException(400, str(e)) from e


@router.get("/{set_id}")
def get_set(set_id: int) -> dict:
    return _or_404(set_id)


@router.delete("/{set_id}", status_code=204)
def delete_set(set_id: int) -> None:
    try:
        trainsets.delete_set(INDEX_DB, set_id)
    except trainsets.TrainingSetNotFoundError as e:
        raise HTTPException(404, str(e)) from e
    except trainsets.LockedError as e:
        raise HTTPException(400, str(e)) from e


class CopyBody(BaseModel):
    name: str = Field(min_length=1, max_length=100)


@router.post("/{set_id}/copy", status_code=201)
def copy_set(set_id: int, body: CopyBody) -> dict:
    _or_404(set_id)
    try:
        return trainsets.copy_set(INDEX_DB, set_id, body.name)
    except ValueError as e:
        raise HTTPException(400, str(e)) from e


class MergeBody(BaseModel):
    image_set_ids: list[int] = Field(min_length=1)


@router.post("/{set_id}/merge")
def merge_sets(set_id: int, body: MergeBody) -> dict:
    _or_404(set_id)
    try:
        return trainsets.merge_image_sets(INDEX_DB, set_id, body.image_set_ids)
    except trainsets.LockedError as e:
        raise HTTPException(400, str(e)) from e
    except ValueError as e:
        raise HTTPException(400, str(e)) from e


@router.get("/{set_id}/items")
def list_items(set_id: int, offset: int = 0, limit: int = 50) -> dict:
    _or_404(set_id)
    limit = min(max(limit, 1), 200)
    return trainsets.list_items(INDEX_DB, set_id, offset, limit)


@router.get("/{set_id}/items/sample")
def sample_items(set_id: int, n: int = 10) -> list[dict]:
    _or_404(set_id)
    return trainsets.sample_items(INDEX_DB, set_id, min(max(n, 1), 50))


@router.get("/{set_id}/generations")
def set_generations(set_id: int, limit: int = 12) -> list[dict]:
    """该训练集所有模型断点产出的最近生成图(概览页)。"""
    _or_404(set_id)
    return gen_service.list_for_set(INDEX_DB, set_id, min(max(limit, 1), 50))


class RenameBody(BaseModel):
    name: str = Field(max_length=300)


@router.patch("/{set_id}/items/{ref}", status_code=204)
def rename_item(set_id: int, ref: str, body: RenameBody) -> None:
    try:
        trainsets.rename_item(INDEX_DB, set_id, ref, body.name)
    except trainsets.TrainingSetNotFoundError as e:
        raise HTTPException(404, str(e)) from e
    except trainsets.LockedError as e:
        raise HTTPException(400, str(e)) from e


@router.delete("/{set_id}/items/{ref}", status_code=204)
def remove_item(set_id: int, ref: str) -> None:
    try:
        trainsets.remove_item(INDEX_DB, set_id, ref)
    except trainsets.TrainingSetNotFoundError as e:
        raise HTTPException(404, str(e)) from e
    except trainsets.LockedError as e:
        raise HTTPException(400, str(e)) from e


class TrainTokenizerBody(BaseModel):
    vocab_size: int = Field(default=10000, ge=256, le=65536)
    max_seq_len: int = Field(default=16, ge=4, le=128)
    min_frequency: int = Field(default=2, ge=1, le=1000)


@router.post("/{set_id}/tokenizer/train", status_code=202)
def train_tokenizer(set_id: int, body: TrainTokenizerBody, request: Request) -> dict:
    st = _or_404(set_id)
    if st["locked"]:
        raise HTTPException(400, "训练集已锁定,不可再训练分词器")

    def job(update, _cancel) -> dict:
        return tok_core.train_for_set(
            INDEX_DB, TOKENIZERS_DIR, set_id,
            body.vocab_size, body.max_seq_len, body.min_frequency, update=update,
        )

    task = request.app.state.task_runner.submit("tokenize", f"训练分词器「{st['name']}」", job)
    return {"task_id": task.id}


@router.post("/{set_id}/tokenizer/retrain", status_code=202)
def retrain_tokenizer(set_id: int, body: TrainTokenizerBody, request: Request) -> dict:
    st = _or_404(set_id)
    if st["tokenizer_id"] is None:
        raise HTTPException(400, "训练集尚无分词器,请直接训练")
    if st["model_count"]:  # 快速失败:模型固定参数绑死旧词表,不进任务队列
        raise HTTPException(400, "训练集已有模型,重训会使模型失效,不可重训分词器")

    def job(update, _cancel) -> dict:
        return tok_core.retrain_for_set(
            INDEX_DB, TOKENIZERS_DIR, set_id,
            body.vocab_size, body.max_seq_len, body.min_frequency, update=update,
        )

    task = request.app.state.task_runner.submit("tokenize", f"重训分词器「{st['name']}」", job)
    return {"task_id": task.id}


class AdoptBody(BaseModel):
    tokenizer_id: int


@router.post("/{set_id}/tokenizer/adopt", status_code=204)
def adopt_tokenizer(set_id: int, body: AdoptBody) -> None:
    _or_404(set_id)
    try:
        tok_core.adopt_tokenizer(INDEX_DB, set_id, body.tokenizer_id)
    except tok_core.TokenizerNotFoundError as e:
        raise HTTPException(404, str(e)) from e
    except ValueError as e:
        raise HTTPException(400, str(e)) from e
