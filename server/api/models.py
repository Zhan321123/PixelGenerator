"""模型档案与训练调度路由:薄层,仅参数校验与转发。挂载于 /api/models。"""
from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field

from ..config import CHECKPOINTS_DIR, IMAGES_DIR, INDEX_DB
from ..core.training import models as svc
from ..core.training import trainer

router = APIRouter()


class FixedBody(BaseModel):
    output_size: int = 16
    patch_size: int = 2
    hidden_size: int = 384
    num_heads: int = 6
    mlp_ratio: float = 4.0
    dropout_prob: float = 0.1
    depth: int = 10
    text_depth: int = 2


class CreateBody(BaseModel):
    training_set_id: int
    name: str = ""
    fixed: FixedBody = Field(default_factory=FixedBody)


class TrainBody(BaseModel):
    num_epochs: int = Field(default=100, ge=1, le=100000)
    batch_size: int = Field(default=64, ge=1, le=4096)
    num_workers: int = Field(default=0, ge=0, le=16)
    lr: float = Field(default=3e-4, gt=0, le=1)
    optimizer: str = Field(default="adamw", pattern="^(adamw|muon)$")
    ema_decay: float = Field(default=0.999, ge=0.9, lt=1.0)
    save_every: int = Field(default=1000, ge=10, le=1000000)
    ckpt_id: int | None = None
    adamw_lr: float | None = Field(default=None, gt=0, le=1)  # muon 伴随组,缺省自适应


class DeriveBody(BaseModel):
    checkpoint_id: int
    target_training_set_id: int
    name: str = ""


def _get_or_404(model_id: int) -> dict:
    try:
        return svc.get_model(INDEX_DB, model_id)
    except svc.ModelNotFoundError as e:
        raise HTTPException(404, str(e)) from e


@router.post("/estimate")
def estimate_params(body: CreateBody) -> dict:
    """参数预算预览:meta 设备计数,不落库。"""
    try:
        return {"params": svc.estimate_params_for_set(
            INDEX_DB, body.training_set_id, body.fixed.model_dump())}
    except ValueError as e:
        raise HTTPException(400, str(e)) from e


@router.post("", status_code=201)
def create_model(body: CreateBody) -> dict:
    try:
        return svc.create_model(INDEX_DB, IMAGES_DIR, training_set_id=body.training_set_id,
                                name=body.name, fixed=body.fixed.model_dump())
    except ValueError as e:
        raise HTTPException(400, str(e)) from e


@router.get("")
def list_models(training_set_id: int) -> list[dict]:
    return svc.list_models(INDEX_DB, training_set_id)


@router.get("/{model_id}")
def get_model(model_id: int) -> dict:
    d = _get_or_404(model_id)
    d["storage_bytes"] = svc.storage_bytes(CHECKPOINTS_DIR, model_id)
    return d


@router.delete("/{model_id}", status_code=204)
def delete_model(model_id: int, request: Request) -> None:
    _get_or_404(model_id)
    if request.app.state.task_runner.find_running("train", model_id=model_id):
        raise HTTPException(409, "模型正在训练,先停止再删除")
    try:
        svc.delete_model(INDEX_DB, CHECKPOINTS_DIR, model_id)
    except ValueError as e:
        raise HTTPException(400, str(e)) from e


@router.post("/{model_id}/derive", status_code=201)
def derive_model(model_id: int, body: DeriveBody) -> dict:
    _get_or_404(model_id)
    try:
        return svc.derive_model(INDEX_DB, IMAGES_DIR, model_id=model_id,
                                checkpoint_id=body.checkpoint_id,
                                target_training_set_id=body.target_training_set_id,
                                name=body.name)
    except ValueError as e:
        raise HTTPException(400, str(e)) from e


@router.post("/{model_id}/train", status_code=202)
def start_train(model_id: int, body: TrainBody, request: Request) -> dict:
    m = _get_or_404(model_id)
    if request.app.state.task_runner.find_running("train", model_id=model_id):
        raise HTTPException(409, "该模型已在训练中")
    temp = body.model_dump()
    if temp["ckpt_id"] is not None:  # 起点断点兼容性预检(快速失败,不进任务队列)
        other = svc.ckpt_fixed(INDEX_DB, temp["ckpt_id"])
        if other is None:
            raise HTTPException(400, f"起点断点不存在: {temp['ckpt_id']}")
        try:
            svc.assert_ckpt_compatible(m["fixed"], other)
        except ValueError as e:
            raise HTTPException(400, str(e)) from e
    task = request.app.state.task_runner.submit(
        "train", f"训练「{m['name']}」",
        lambda u, cancel: trainer.run(INDEX_DB, IMAGES_DIR, CHECKPOINTS_DIR,
                                      model_id, temp, u, cancel),
        lane="train", meta={"model_id": model_id})
    return {"task_id": task.id}


@router.post("/{model_id}/stop", status_code=202)
def stop_train(model_id: int, request: Request) -> dict:
    task = request.app.state.task_runner.find_running("train", model_id=model_id)
    if task is None:
        raise HTTPException(404, "该模型没有正在进行的训练")
    request.app.state.task_runner.cancel(task.id)
    return {"task_id": task.id}


@router.get("/{model_id}/checkpoints")
def list_checkpoints(model_id: int) -> list[dict]:
    _get_or_404(model_id)
    return svc.list_checkpoints(INDEX_DB, CHECKPOINTS_DIR, model_id)


@router.delete("/{model_id}/checkpoints/{ckpt_id}", status_code=204)
def delete_checkpoint(model_id: int, ckpt_id: int, request: Request) -> None:
    _get_or_404(model_id)
    if request.app.state.task_runner.find_running("train", model_id=model_id):
        raise HTTPException(409, "模型正在训练,先停止再删断点")
    try:
        svc.delete_checkpoint(INDEX_DB, CHECKPOINTS_DIR, model_id, ckpt_id)
    except svc.CheckpointNotFoundError as e:
        raise HTTPException(404, str(e)) from e


@router.get("/{model_id}/checkpoints/{ckpt_id}/sample")
def checkpoint_sample(model_id: int, ckpt_id: int) -> FileResponse:
    for c in svc.list_checkpoints(INDEX_DB, CHECKPOINTS_DIR, model_id):
        if c["id"] == ckpt_id:
            png = svc.sample_png_path(c["path"], c["step"])
            if png.exists():
                return FileResponse(png, headers={"Cache-Control": "public, max-age=31536000, immutable"})
            raise HTTPException(404, "该断点无探针样图")
    raise HTTPException(404, "断点不存在")


@router.get("/{model_id}/metrics")
def list_metrics(model_id: int) -> list[dict]:
    _get_or_404(model_id)
    return svc.list_metrics(INDEX_DB, model_id)


@router.get("/{model_id}/compatible-checkpoints")
def compatible_checkpoints(model_id: int) -> list[dict]:
    _get_or_404(model_id)
    return svc.compatible_checkpoints(INDEX_DB, model_id)
