"""训练数据装配:训练集索引 → 内存像素数组 + token id 矩阵。

自动缩放规则(design):imgSize < outputSize 且整除 → 最近邻放大;> outputSize /
非方形 / 不整除 → 跳过并计数。像素画 KB 级,全量预载内存;超上限明确报错。
"""
import random
from collections import Counter
from pathlib import Path

import numpy as np
from PIL import Image
from tokenizers import Tokenizer

from ...db import connect
from ..dataset.images import decode_png

MAX_PRELOAD_BYTES = 2 * 1024**3  # 预载上限(2GB);超出需流式训练,后续版本


class DataTooLargeError(Exception):
    """数据集预载超内存上限。"""


def _set_rows(conn, training_set_id: int) -> list:
    return conn.execute(
        """SELECT ti.name, i.path
           FROM training_set_items ti JOIN images i ON i.ref = ti.image_ref
           WHERE ti.training_set_id = ?""",
        (training_set_id,),
    ).fetchall()


def _prepare(img: Image.Image, output_size: int) -> np.ndarray | str:
    """返回 RGBA uint8 数组,或跳过原因字符串。"""
    w, h = img.size
    if w != h:
        return "nonsquare"
    if w > output_size:
        return "oversize"
    if output_size % w != 0:
        return "incompatible"
    img = img.convert("RGBA")
    if w < output_size:
        img = img.resize((output_size, output_size), Image.NEAREST)
    return np.asarray(img, dtype=np.uint8)


def encode_names(tokenizer_path: str, max_seq_len: int, names: list[str]) -> np.ndarray:
    """bos/eos 模板与截断随分词器文件;此处仅补 padding 对齐到 max_seq_len。"""
    tok = Tokenizer.from_file(tokenizer_path)
    pad_id = tok.token_to_id("<|pad|>")
    tok.enable_padding(length=max_seq_len, pad_id=pad_id, pad_token="<|pad|>")
    return np.array([e.ids for e in tok.encode_batch(names)], dtype=np.int64)


def load_training_data(db_path: Path, images_dir: Path, training_set_id: int,
                       output_size: int, tokenizer_path: str, max_seq_len: int,
                       update=None) -> dict:
    """全量装配:返回 images(N,s,s,4 uint8)、token_ids(N,T int64)、skipped 计数。"""
    with connect(db_path) as conn:
        rows = _set_rows(conn, training_set_id)
    if not rows:
        raise ValueError("训练集为空,无法训练")
    total = len(rows)
    need = total * output_size * output_size * 4
    if need > MAX_PRELOAD_BYTES:
        raise DataTooLargeError(
            f"{total} 张 {output_size}² 约需 {need / 1024**3:.1f}GB,超预载上限 "
            f"{MAX_PRELOAD_BYTES // 1024**3}GB;流式训练后续版本支持"
        )

    token_ids = encode_names(tokenizer_path, max_seq_len, [r["name"] for r in rows])
    images = np.empty((total, output_size, output_size, 4), dtype=np.uint8)
    kept_idx: list[int] = []
    skipped: Counter[str] = Counter()
    for i, r in enumerate(rows):
        if update and i % 2000 == 0:
            update(i, total, "装配训练数据")
        try:
            img = decode_png((images_dir / r["path"]).read_bytes())
        except Exception:
            skipped["undecodable"] += 1
            continue
        out = _prepare(img, output_size)
        if isinstance(out, str):
            skipped[out] += 1
            continue
        images[len(kept_idx)] = out
        kept_idx.append(i)
    return {
        "images": images[: len(kept_idx)],
        "token_ids": token_ids[kept_idx] if kept_idx else np.empty((0, max_seq_len), np.int64),
        "skipped": dict(skipped),
        "total": total,
    }


def estimate_mean_std(db_path: Path, images_dir: Path, training_set_id: int,
                      output_size: int, sample: int = 8192, seed: int = 0) -> tuple[list, list]:
    """抽样估算归一化 mean/std([0,1] 空间,逐通道);数千张即稳定,不全量解码。"""
    with connect(db_path) as conn:
        rows = _set_rows(conn, training_set_id)
    if not rows:
        raise ValueError("训练集为空,无法统计 mean/std")
    if len(rows) > sample:
        rows = random.Random(seed).sample(rows, sample)
    sumc = np.zeros(4, dtype=np.float64)
    sumsq = np.zeros(4, dtype=np.float64)
    pixels = 0
    for r in rows:
        try:
            img = decode_png((images_dir / r["path"]).read_bytes())
        except Exception:
            continue
        out = _prepare(img, output_size)
        if isinstance(out, str):
            continue
        a = out.reshape(-1, 4).astype(np.float64) / 255.0
        sumc += a.sum(axis=0)
        sumsq += (a * a).sum(axis=0)
        pixels += a.shape[0]
    if pixels == 0:
        raise ValueError(f"训练集在 outputSize={output_size} 下无可用图片")
    mean = sumc / pixels
    var = np.maximum(sumsq / pixels - mean * mean, 1e-12)
    return mean.tolist(), np.sqrt(var).tolist()
