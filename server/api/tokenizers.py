"""分词器路由。挂载于 /api/tokenizers。"""
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from ..config import INDEX_DB
from ..core.training import tokenizer as tok_core

router = APIRouter()


@router.get("")
def list_tokenizers() -> list[dict]:
    return tok_core.list_tokenizers(INDEX_DB)


@router.get("/{tokenizer_id}")
def get_tokenizer(tokenizer_id: int) -> dict:
    try:
        return tok_core.get_tokenizer(INDEX_DB, tokenizer_id)
    except tok_core.TokenizerNotFoundError as e:
        raise HTTPException(404, str(e)) from e


class EncodeBody(BaseModel):
    text: str = Field(max_length=1000)


@router.post("/{tokenizer_id}/encode")
def encode(tokenizer_id: int, body: EncodeBody) -> dict:
    try:
        return tok_core.encode(INDEX_DB, tokenizer_id, body.text)
    except tok_core.TokenizerNotFoundError as e:
        raise HTTPException(404, str(e)) from e
