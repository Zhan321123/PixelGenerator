"""生成服务:加载断点 EMA 权重,Rectified Flow Euler 采样,批次落盘落库。

- 出图用 EMA 权重(design);ckpt 自描述带 fixed,结构以断点内嵌为准
- 一批 = 一次任务:outputs/gen_<时间戳>_<rand>/ 目录,每图一行 generations 记录
- 真删除:删文件 + 删行;清空 = 删全部批目录与记录
"""
import json
import re
import shutil
import uuid
from datetime import datetime, timezone
from pathlib import Path

import torch
from PIL import Image

from ...db import connect
from ..model.dit import from_config
from ..model.flow import denorm_to_uint8, resolution_shift, sample_euler
from ..training.data import encode_names

GEN_BATCH = 32  # 单次前向图像数(CFG 翻倍占显存),64² 大模型下防 OOM


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _slug(prompt: str) -> str:
    s = re.sub(r"[^a-z0-9]+", "_", prompt.lower()).strip("_")
    return s[:24] or "untitled"


def run(db_path: Path, outputs_dir: Path, *, checkpoint_id: int, prompts: list[str],
        count_per_prompt: int, cfg_scale: float, steps: int, update, cancel) -> dict:
    with connect(db_path) as conn:
        crow = conn.execute("SELECT * FROM checkpoints WHERE id=?",
                            (checkpoint_id,)).fetchone()
        if crow is None:
            raise ValueError(f"断点不存在: {checkpoint_id}")
        mrow = conn.execute("SELECT * FROM models WHERE id=?",
                            (crow["model_id"],)).fetchone()
        tok = conn.execute(
            """SELECT t.* FROM tokenizers t
               WHERE t.id = ?""",
            (json.loads(mrow["fixed_json"])["tokenizer_id"],),
        ).fetchone()
    fixed = json.loads(mrow["fixed_json"])

    prompts = [p.strip() for p in prompts if p.strip()]
    if not prompts:
        raise ValueError("提示词为空")

    device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    model = from_config(fixed).to(device)
    ck = torch.load(crow["path"], map_location=device, weights_only=False)
    ema = ck["ema"]
    with torch.no_grad():  # 出图用 EMA
        for k, v in model.named_parameters():
            v.copy_(ema[k].to(device))
    model.eval()

    batch_id = f"gen_{datetime.now().strftime('%Y%m%d_%H%M%S')}_{uuid.uuid4().hex[:6]}"
    batch_dir = outputs_dir / batch_id
    batch_dir.mkdir(parents=True, exist_ok=True)
    shift = resolution_shift(model.grid * model.grid)
    params = {"cfg_scale": cfg_scale, "steps": steps,
              "count_per_prompt": count_per_prompt, "batch": batch_id}

    plan = [(p, i) for p in prompts for i in range(count_per_prompt)]
    total = len(plan)
    saved = 0
    update(0, total, f"共 {len(prompts)} 词 × {count_per_prompt}")
    for start in range(0, total, GEN_BATCH):
        if cancel.is_set():
            break
        chunk = plan[start:start + GEN_BATCH]
        ids = torch.from_numpy(encode_names(
            tok["path"], tok["max_seq_len"], [p for p, _ in chunk])).to(device)
        with torch.autocast(device.type, torch.bfloat16, enabled=device.type == "cuda"):
            x1 = sample_euler(model, ids, fixed["output_size"], steps, cfg_scale,
                              shift=shift, device=device)
        imgs = denorm_to_uint8(x1, fixed["mean"], fixed["std"])
        rows = []
        for (prompt, _), arr in zip(chunk, imgs):
            fname = f"{saved:03d}_{_slug(prompt)}.png"
            Image.fromarray(arr, "RGBA").save(batch_dir / fname, "PNG")
            rows.append((checkpoint_id, prompt, json.dumps(params),
                         str(batch_dir / fname), batch_id, _now()))
            saved += 1
        with connect(db_path) as conn:
            conn.executemany(
                """INSERT INTO generations(checkpoint_id, prompt, params_json, path, batch, created_at)
                   VALUES (?,?,?,?,?,?)""",
                rows)
        update(saved, total, f"已生成 {saved}/{total}")
    return {"generated": saved, "canceled": cancel.is_set()}


def list_history(db_path: Path, limit: int = 200) -> list[dict]:
    with connect(db_path) as conn:
        rows = conn.execute(
            """SELECT g.id, g.prompt, g.path, g.batch, g.params_json, g.created_at,
                      c.step, m.id AS model_id, m.name AS model_name
               FROM generations g
               JOIN checkpoints c ON c.id = g.checkpoint_id
               JOIN models m ON m.id = c.model_id
               ORDER BY g.id DESC LIMIT ?""",
            (limit,),
        ).fetchall()
    out = []
    for r in rows:
        d = dict(r)
        params = json.loads(d.pop("params_json"))
        d["cfg_scale"] = params.get("cfg_scale")
        d["steps"] = params.get("steps")
        out.append(d)
    return out


def list_for_set(db_path: Path, set_id: int, limit: int) -> list[dict]:
    """训练集概览用:该集所有模型断点产出的最近生成图。"""
    with connect(db_path) as conn:
        rows = conn.execute(
            """SELECT g.id, g.prompt, g.created_at, c.step, m.name AS model_name
               FROM generations g
               JOIN checkpoints c ON c.id = g.checkpoint_id
               JOIN models m ON m.id = c.model_id
               WHERE m.training_set_id=?
               ORDER BY g.id DESC LIMIT ?""",
            (set_id, limit),
        ).fetchall()
        return [dict(r) for r in rows]


def delete_generation(db_path: Path, gen_id: int) -> None:
    """真删除:文件 + 行;批目录空则一并移除。"""
    with connect(db_path) as conn:
        row = conn.execute("SELECT path FROM generations WHERE id=?", (gen_id,)).fetchone()
        if row is None:
            raise ValueError(f"生成记录不存在: {gen_id}")
        path = Path(row["path"])
        conn.execute("DELETE FROM generations WHERE id=?", (gen_id,))
    path.unlink(missing_ok=True)
    parent = path.parent
    if parent.name.startswith("gen_") and parent.exists() and not any(parent.iterdir()):
        parent.rmdir()


def clear_generations(db_path: Path, outputs_dir: Path) -> int:
    """清空全部生成结果(真删除),返回删除张数。"""
    with connect(db_path) as conn:
        paths = [r["path"] for r in conn.execute("SELECT path FROM generations").fetchall()]
        conn.execute("DELETE FROM generations")
    dirs = set()
    for p in paths:
        path = Path(p)
        path.unlink(missing_ok=True)
        if path.parent.name.startswith("gen_"):
            dirs.add(path.parent)
    for d in dirs:
        shutil.rmtree(d, ignore_errors=True)
    return len(paths)
