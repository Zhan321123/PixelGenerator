"""全局设置路由:薄层。挂载于 /api/settings。"""
from typing import Literal

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from ..config import INDEX_DB
from ..core import settings as svc

router = APIRouter()


class SettingsBody(BaseModel):
    train_prompts: list[str] = Field(default_factory=list, max_length=svc.MAX_TRAIN_PROMPTS)
    gen_prompts: list[str] = Field(default_factory=list, max_length=svc.MAX_GEN_PROMPTS)
    bg_fill: Literal["grid1", "grid8", "white", "black"] = "grid8"


@router.get("")
def get_settings() -> dict:
    return svc.get(INDEX_DB)


@router.put("")
def put_settings(body: SettingsBody) -> dict:
    try:
        return svc.update(INDEX_DB, body.train_prompts, body.gen_prompts, body.bg_fill)
    except ValueError as e:
        raise HTTPException(422, str(e)) from e
