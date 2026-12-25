"""全局设置:KV 落库(settings 表,值为 JSON),缺省值合并返回。"""
import json
from pathlib import Path

from ..db import connect

MAX_TRAIN_PROMPTS = 25  # 断点探针词上限(5×5 网格)
MAX_GEN_PROMPTS = 50    # 与出图接口 prompts 上限一致

DEFAULTS = {
    "train_prompts": ["sword", "shield", "potion", "slime"],  # 断点效果预览词
    "gen_prompts": [],                                        # 出图页预填词
}


def _clean(prompts: list, limit: int, label: str) -> list[str]:
    out = [p.strip() for p in prompts if p.strip()]
    if len(out) > limit:
        raise ValueError(f"{label}最多 {limit} 个(当前 {len(out)} 个)")
    return out


def get(db_path: Path) -> dict:
    with connect(db_path) as conn:
        rows = conn.execute("SELECT key, value FROM settings").fetchall()
    stored = {r["key"]: json.loads(r["value"]) for r in rows}
    return {**DEFAULTS, **stored}


def update(db_path: Path, train_prompts: list, gen_prompts: list) -> dict:
    values = {
        "train_prompts": _clean(train_prompts, MAX_TRAIN_PROMPTS, "训练时提示词"),
        "gen_prompts": _clean(gen_prompts, MAX_GEN_PROMPTS, "生成时提示词"),
    }
    with connect(db_path) as conn:
        for k, v in values.items():
            conn.execute("INSERT OR REPLACE INTO settings(key, value) VALUES (?,?)",
                         (k, json.dumps(v, ensure_ascii=False)))
    return values
