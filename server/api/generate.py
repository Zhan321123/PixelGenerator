"""生成路由:薄层。挂载于 /api/generate。"""
from pathlib import Path

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field

from ..config import INDEX_DB, OUTPUTS_DIR
from ..core.generate import service

router = APIRouter()


class GenerateBody(BaseModel):
    checkpoint_id: int
    prompts: list[str] = Field(min_length=1, max_length=50)
    count_per_prompt: int = Field(default=4, ge=1, le=64)
    cfg_scale: float = Field(default=4.0, ge=1.0, le=30.0)
    steps: int = Field(default=20, ge=1, le=200)


@router.post("", status_code=202)
def generate(body: GenerateBody, request: Request) -> dict:
    # GPU 单卡:与训练同泳道串行,避免显存争抢
    task = request.app.state.task_runner.submit(
        "generate", f"生成 {len(body.prompts)} 词 × {body.count_per_prompt}",
        lambda u, cancel: service.run(
            INDEX_DB, OUTPUTS_DIR, checkpoint_id=body.checkpoint_id,
            prompts=body.prompts, count_per_prompt=body.count_per_prompt,
            cfg_scale=body.cfg_scale, steps=body.steps, update=u, cancel=cancel),
        lane="train", meta={"checkpoint_id": body.checkpoint_id})
    return {"task_id": task.id}


# 静态路径先于 /{gen_id} 注册
@router.get("/history")
def history(limit: int = 200) -> list[dict]:
    return service.list_history(INDEX_DB, min(max(limit, 1), 1000))


@router.delete("", status_code=204)
def clear_all() -> None:
    service.clear_generations(INDEX_DB, OUTPUTS_DIR)


@router.get("/{gen_id}/image")
def image(gen_id: int) -> FileResponse:
    from ..db import connect
    with connect(INDEX_DB) as conn:
        row = conn.execute("SELECT path FROM generations WHERE id=?", (gen_id,)).fetchone()
    if row is None or not Path(row["path"]).exists():
        raise HTTPException(404, "生成图不存在")
    return FileResponse(row["path"],
                        headers={"Cache-Control": "public, max-age=31536000, immutable"})


@router.delete("/{gen_id}", status_code=204)
def delete_one(gen_id: int) -> None:
    try:
        service.delete_generation(INDEX_DB, gen_id)
    except ValueError as e:
        raise HTTPException(404, str(e)) from e
