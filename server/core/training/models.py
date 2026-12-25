"""模型档案服务:固定参数落地、派生(微调分叉)、断点兼容查询、删除。

- 固定参数创建即落地,开训后无修改入口(天然锁定);mean/std 创建时按训练集抽样估算
- 派生 = 复制固定参数 + mean/std 按目标训练集重算 + 选定起点断点;目标集须绑定同一分词器
- 断点兼容 = 结构键(STRUCT_KEYS)全等,允许跨训练集(微调场景)
"""
import json
import shutil
import sqlite3
from datetime import datetime, timezone
from pathlib import Path

import torch
from tokenizers import Tokenizer

from ...db import connect
from ..model.dit import from_config
from .data import estimate_mean_std

# 结构兼容键:决定 ckpt 能否互换加载(tokenizer 绑定词表,故一并纳入)
STRUCT_KEYS = (
    "tokenizer_id", "vocab_size", "max_seq_len", "pad_token_id",
    "output_size", "patch_size", "hidden_size", "num_heads",
    "mlp_ratio", "dropout_prob", "depth", "text_depth",
)


class ModelNotFoundError(Exception):
    pass


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def count_params(fixed: dict) -> int:
    """meta 设备实例化计数,零显存零内存。"""
    with torch.device("meta"):
        m = from_config(fixed)
    return sum(p.numel() for p in m.parameters())


def estimate_params_for_set(db_path: Path, training_set_id: int, fixed: dict) -> int:
    """参数预算预览:补齐分词器相关键后计数,不落库。"""
    with connect(db_path) as conn:
        tok = _tokenizer_of(conn, training_set_id)
    f = dict(fixed)
    f.update(tokenizer_id=tok["id"], vocab_size=tok["vocab_size"],
             max_seq_len=tok["max_seq_len"], pad_token_id=0)
    _validate_fixed(f)
    return count_params(f)


def ckpt_fixed(db_path: Path, ckpt_id: int) -> dict | None:
    """断点所属模型的固定参数(兼容性预检用)。"""
    with connect(db_path) as conn:
        row = conn.execute(
            """SELECT m.fixed_json FROM checkpoints c
               JOIN models m ON m.id = c.model_id WHERE c.id=?""",
            (ckpt_id,),
        ).fetchone()
    return json.loads(row["fixed_json"]) if row else None


def _validate_fixed(f: dict) -> None:
    if not (16 <= f["output_size"] <= 128 and f["output_size"] % 16 == 0):
        raise ValueError("outputSize 须为 16 的倍数且 ≤128")
    if f["patch_size"] not in (1, 2, 4, 8) or f["output_size"] % f["patch_size"] != 0:
        raise ValueError("patchSize 须 ∈ {1,2,4,8} 且整除 outputSize")
    if f["hidden_size"] % f["num_heads"] != 0:
        raise ValueError("hiddenSize 须被 numHead 整除")
    if (f["hidden_size"] // f["num_heads"]) % 4 != 0:
        raise ValueError("head_dim(hiddenSize/numHead)须被 4 整除(RoPE 2D)")
    if not (1 <= f["depth"] <= 48 and 1 <= f["text_depth"] <= 8):
        raise ValueError("depth ∈ [1,48],text_depth ∈ [1,8]")
    if not (0 <= f["dropout_prob"] < 1 and 1 <= f["mlp_ratio"] <= 8):
        raise ValueError("dropoutProb ∈ [0,1),mlpRatio ∈ [1,8]")


def _tokenizer_of(conn: sqlite3.Connection, training_set_id: int) -> sqlite3.Row:
    row = conn.execute(
        "SELECT locked, tokenizer_id FROM training_sets WHERE id=?", (training_set_id,)
    ).fetchone()
    if row is None:
        raise ValueError(f"训练集不存在: {training_set_id}")
    if not row["locked"] or row["tokenizer_id"] is None:
        raise ValueError("训练集尚无分词器,不可建模型(先训练或借用分词器)")
    return conn.execute(
        "SELECT * FROM tokenizers WHERE id=?", (row["tokenizer_id"],)
    ).fetchone()


def _row_to_dict(row: sqlite3.Row) -> dict:
    d = dict(row)
    d["fixed"] = json.loads(d.pop("fixed_json"))
    temp = d.pop("temp_json")
    d["temp"] = json.loads(temp) if temp else None
    return d


def get_model(db_path: Path, model_id: int) -> dict:
    with connect(db_path) as conn:
        row = conn.execute("SELECT * FROM models WHERE id=?", (model_id,)).fetchone()
        if row is None:
            raise ModelNotFoundError(f"模型不存在: {model_id}")
        return _row_to_dict(row)


def list_models(db_path: Path, training_set_id: int) -> list[dict]:
    with connect(db_path) as conn:
        rows = conn.execute(
            """SELECT m.*, (SELECT COUNT(*) FROM checkpoints c WHERE c.model_id = m.id) AS ckpt_count
               FROM models m WHERE m.training_set_id=? ORDER BY m.id""",
            (training_set_id,),
        ).fetchall()
        out = []
        for r in rows:
            d = _row_to_dict(r)
            d["params_count"] = d["fixed"].get("params_count")
            d.pop("fixed")  # 列表视图不带大 JSON
            out.append(d)
        return out


def create_model(db_path: Path, images_dir: Path, *, training_set_id: int,
                 name: str, fixed: dict) -> dict:
    with connect(db_path) as conn:
        tok = _tokenizer_of(conn, training_set_id)
        f = dict(fixed)
        f["tokenizer_id"] = tok["id"]
        f["vocab_size"] = tok["vocab_size"]
        f["max_seq_len"] = tok["max_seq_len"]
        f["pad_token_id"] = Tokenizer.from_file(tok["path"]).token_to_id("<|pad|>")
        _validate_fixed(f)
        f["params_count"] = count_params(f)
        mean, std = estimate_mean_std(db_path, images_dir, training_set_id, f["output_size"])
        f["mean"] = [round(v, 6) for v in mean]
        f["std"] = [round(v, 6) for v in std]
        cur = conn.execute(
            """INSERT INTO models(training_set_id, name, fixed_json, status, created_at)
               VALUES (?,?,?, 'configuring', ?)""",
            (training_set_id, name, json.dumps(f), _now()),
        )
        model_id = cur.lastrowid
        if not name:
            conn.execute("UPDATE models SET name=? WHERE id=?", (f"模型 {model_id}", model_id))
    return get_model(db_path, model_id)


def derive_model(db_path: Path, images_dir: Path, *, model_id: int, checkpoint_id: int,
                 target_training_set_id: int, name: str) -> dict:
    """微调分叉:固定参数随源模型,mean/std 按目标集重算;建议 temp 预填 lr/10。"""
    parent = get_model(db_path, model_id)
    with connect(db_path) as conn:
        ckpt = conn.execute(
            "SELECT * FROM checkpoints WHERE id=? AND model_id=?", (checkpoint_id, model_id)
        ).fetchone()
        if ckpt is None:
            raise ValueError("起点断点不属于源模型")
        tok = _tokenizer_of(conn, target_training_set_id)
        if tok["id"] != parent["fixed"]["tokenizer_id"]:
            raise ValueError("目标训练集须绑定同一分词器(可对该集执行'借用')")
        f = {k: v for k, v in parent["fixed"].items()
             if k not in ("mean", "std", "params_count")}
        mean, std = estimate_mean_std(db_path, images_dir, target_training_set_id, f["output_size"])
        f["mean"] = [round(v, 6) for v in mean]
        f["std"] = [round(v, 6) for v in std]
        suggest = {"ckpt_id": checkpoint_id}
        if parent["temp"] and parent["temp"].get("lr"):
            suggest["lr"] = parent["temp"]["lr"] / 10  # 微调 lr 默认降为 1/10
        cur = conn.execute(
            """INSERT INTO models(training_set_id, name, fixed_json, status, parent_model_id,
                                  temp_json, created_at)
               VALUES (?,?,?, 'configuring', ?, ?, ?)""",
            (target_training_set_id, name, json.dumps(f), model_id,
             json.dumps(suggest), _now()),
        )
        new_id = cur.lastrowid
        if not name:
            conn.execute(
                "UPDATE models SET name=? WHERE id=?",
                (f"{parent['name']}-微调{new_id}", new_id),
            )
    return get_model(db_path, new_id)


def save_temp(db_path: Path, model_id: int, temp: dict) -> None:
    with connect(db_path) as conn:
        conn.execute("UPDATE models SET temp_json=? WHERE id=?",
                     (json.dumps(temp), model_id))


def set_status(db_path: Path, model_id: int, status: str) -> None:
    with connect(db_path) as conn:
        conn.execute("UPDATE models SET status=? WHERE id=?", (status, model_id))


def delete_model(db_path: Path, checkpoints_dir: Path, model_id: int) -> None:
    get_model(db_path, model_id)  # 404 检查
    shutil.rmtree(checkpoints_dir / str(model_id), ignore_errors=True)
    with connect(db_path) as conn:
        try:
            conn.execute("DELETE FROM models WHERE id=?", (model_id,))
        except sqlite3.IntegrityError as e:
            raise ValueError("存在关联生成记录,不可删除") from e


class CheckpointNotFoundError(Exception):
    pass


def storage_bytes(checkpoints_dir: Path, model_id: int) -> int:
    """模型断点目录磁盘占用(ckpt + 探针样图)。"""
    root = checkpoints_dir / str(model_id)
    if not root.exists():
        return 0
    return sum(p.stat().st_size for p in root.rglob("*") if p.is_file())


def delete_checkpoint(db_path: Path, checkpoints_dir: Path, model_id: int, ckpt_id: int) -> None:
    """删除断点:级联真删其生成图(文件+记录),再删样图/权重文件与断点行。"""
    with connect(db_path) as conn:
        row = conn.execute(
            "SELECT * FROM checkpoints WHERE id=? AND model_id=?", (ckpt_id, model_id)
        ).fetchone()
        if row is None:
            raise CheckpointNotFoundError(f"断点不存在: {ckpt_id}")
        gens = conn.execute(
            "SELECT path FROM generations WHERE checkpoint_id=?", (ckpt_id,)
        ).fetchall()
        conn.execute("DELETE FROM generations WHERE checkpoint_id=?", (ckpt_id,))
        conn.execute("DELETE FROM checkpoints WHERE id=?", (ckpt_id,))
    for g in gens:  # 生成图真删除;批目录空则一并移除
        p = Path(g["path"])
        p.unlink(missing_ok=True)
        if p.parent.name.startswith("gen_") and p.parent.exists() and not any(p.parent.iterdir()):
            p.parent.rmdir()
    sample_png_path(row["path"], row["step"]).unlink(missing_ok=True)
    Path(row["path"]).unlink(missing_ok=True)


def list_checkpoints(db_path: Path, checkpoints_dir: Path, model_id: int) -> list[dict]:
    with connect(db_path) as conn:
        rows = conn.execute(
            "SELECT * FROM checkpoints WHERE model_id=? ORDER BY step", (model_id,)
        ).fetchall()
    out = []
    for r in rows:
        d = dict(r)
        d["metrics"] = json.loads(d.pop("metrics_json"))
        d["has_sample"] = sample_png_path(d["path"], d["step"]).exists()
        out.append(d)
    return out


def list_metrics(db_path: Path, model_id: int) -> list[dict]:
    with connect(db_path) as conn:
        rows = conn.execute(
            "SELECT step, loss, lr FROM train_metrics WHERE model_id=? ORDER BY step",
            (model_id,),
        ).fetchall()
        return [dict(r) for r in rows]


def ckpt_path_for(checkpoints_dir: Path, model_id: int, step: int) -> Path:
    return checkpoints_dir / str(model_id) / f"ckpt-step-{step:07d}.pt"


def sample_png_path(ckpt_path: str | Path, step: int) -> Path:
    return Path(ckpt_path).with_name(f"sample-step-{step:07d}.png")


def _struct(fixed: dict) -> tuple:
    return tuple(fixed.get(k) for k in STRUCT_KEYS)


def assert_ckpt_compatible(model_fixed: dict, ckpt_model_fixed: dict) -> None:
    if _struct(model_fixed) != _struct(ckpt_model_fixed):
        raise ValueError("断点与模型固定参数/分词器不一致,不可作为起点")


def compatible_checkpoints(db_path: Path, model_id: int) -> list[dict]:
    """全库结构兼容(含其他训练集)的断点,供续训/微调选起点。"""
    mine = get_model(db_path, model_id)
    out = []
    with connect(db_path) as conn:
        rows = conn.execute(
            """SELECT c.id AS checkpoint_id, c.step, c.metrics_json,
                      m.id AS model_id, m.name AS model_name, m.training_set_id, m.fixed_json
               FROM checkpoints c JOIN models m ON m.id = c.model_id
               ORDER BY c.id DESC"""
        ).fetchall()
    for r in rows:
        if _struct(json.loads(r["fixed_json"])) != _struct(mine["fixed"]):
            continue
        out.append({
            "checkpoint_id": r["checkpoint_id"],
            "step": r["step"],
            "model_id": r["model_id"],
            "model_name": r["model_name"],
            "training_set_id": r["training_set_id"],
            "loss": json.loads(r["metrics_json"]).get("loss"),
            "own": r["model_id"] == model_id,
        })
    return out
