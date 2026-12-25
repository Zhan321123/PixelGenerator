"""分词器:BPE 训练、统计报告、编码预览。产物落地 data/tokenizers/<id>.json。

特殊 token 固定四件套;训练语料 = 训练集全部标注。训练完成即锁定训练集。
"""
import json
import sqlite3
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

from tokenizers import Tokenizer, models, pre_tokenizers, trainers
from tokenizers.processors import TemplateProcessing

from ...db import connect

SPECIAL_TOKENS = ["<|endoftext|>", "<|bos|>", "<|eos|>", "<|pad|>"]
TOP_TOKENS_REPORT = 50  # 词频分布报告的高频 token 数


class TokenizerNotFoundError(Exception):
    pass


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _train(names: list[str], vocab_size: int, max_seq_len: int, min_frequency: int) -> tuple[Tokenizer, dict]:
    """纯训练+统计,不碰数据库(可独立测试)。"""
    tok = Tokenizer(models.BPE())
    tok.pre_tokenizer = pre_tokenizers.ByteLevel(add_prefix_space=False)
    tok.train_from_iterator(
        names,
        trainers.BpeTrainer(
            vocab_size=vocab_size,
            min_frequency=min_frequency,
            special_tokens=SPECIAL_TOKENS,
            show_progress=False,
        ),
    )
    bos_id = tok.token_to_id("<|bos|>")
    eos_id = tok.token_to_id("<|eos|>")
    tok.post_processor = TemplateProcessing(
        single="<|bos|> $A <|eos|>",
        special_tokens=[("<|bos|>", bos_id), ("<|eos|>", eos_id)],
    )

    # 统计在开启截断前测量,反映语料真实长度分布
    encodings = tok.encode_batch(names)
    lengths = [len(e.ids) for e in encodings]
    truncated = sum(1 for l in lengths if l > max_seq_len)
    length_hist = dict(sorted(Counter(lengths).items()))
    id_freq: Counter[int] = Counter()
    for e in encodings:
        id_freq.update(e.ids)
    top_tokens = [[tok.id_to_token(tid), c] for tid, c in id_freq.most_common(TOP_TOKENS_REPORT)]
    unused = sum(1 for i in range(tok.get_vocab_size()) if id_freq[i] == 0)

    tok.enable_truncation(max_seq_len)  # 截断先于 post_processor,eos 得以保留
    stats = {
        "vocab_size": tok.get_vocab_size(),
        "max_seq_len": max_seq_len,
        "min_frequency": min_frequency,
        "caption_count": len(names),
        "empty_captions": sum(1 for n in names if not n.strip()),
        "truncated": truncated,
        "truncation_rate": round(truncated / len(names), 6) if names else 0.0,
        "length_histogram": {str(k): v for k, v in length_hist.items()},
        "top_tokens": top_tokens,
        "unused_tokens": unused,
    }
    return tok, stats


def train_for_set(
    db_path: Path,
    tokenizers_dir: Path,
    set_id: int,
    vocab_size: int,
    max_seq_len: int,
    min_frequency: int,
    update=None,
) -> dict:
    """对训练集训练分词器;成功后训练集锁定并绑定该分词器。"""
    with connect(db_path) as conn:
        _require_trainable(conn, set_id)
        names = [r["name"] for r in conn.execute(
            "SELECT name FROM training_set_items WHERE training_set_id=?", (set_id,)
        ).fetchall()]
    if not names:
        raise ValueError("训练集为空,无法训练分词器")

    if update:
        update(0, 3, f"BPE 训练中({len(names)} 条语料)")
    tok, stats = _train(names, vocab_size, max_seq_len, min_frequency)
    if update:
        update(2, 3, "写入分词器产物")

    tokenizers_dir.mkdir(parents=True, exist_ok=True)
    with connect(db_path) as conn:
        _require_trainable(conn, set_id)  # 训练期间可能被并发锁定,落库前复查
        cur = conn.execute(
            """INSERT INTO tokenizers(training_set_id, path, vocab_size, max_seq_len, min_frequency,
                                      stats_json, created_at)
               VALUES (?,?,?,?,?,?,?)""",
            (set_id, "", stats["vocab_size"], max_seq_len, min_frequency,
             json.dumps(stats, ensure_ascii=False), _now()),
        )
        tok_id = cur.lastrowid
        path = tokenizers_dir / f"{tok_id}.json"
        tok.save(str(path))  # 失败则整个事务回滚,不留空 path 记录
        conn.execute("UPDATE tokenizers SET path=? WHERE id=?", (str(path), tok_id))
        conn.execute(
            "UPDATE training_sets SET locked=1, tokenizer_id=? WHERE id=?", (tok_id, set_id)
        )
    if update:
        update(3, 3, "完成")
    stats["tokenizer_id"] = tok_id
    return stats


def _require_trainable(conn: sqlite3.Connection, set_id: int) -> sqlite3.Row:
    row = conn.execute("SELECT * FROM training_sets WHERE id=?", (set_id,)).fetchone()
    if row is None:
        raise ValueError(f"训练集不存在: {set_id}")
    if row["locked"]:
        raise ValueError("训练集已锁定,不可再训练分词器")
    return row


def retrain_for_set(
    db_path: Path,
    tokenizers_dir: Path,
    set_id: int,
    vocab_size: int,
    max_seq_len: int,
    min_frequency: int,
    update=None,
) -> dict:
    """重训分词器:成功后才替换并清理旧分词器,失败则旧分词器原样保留。

    - 已有模型的训练集禁止重训(模型固定参数绑死旧分词器)
    - 旧分词器仅当本集自建且无其他训练集借用时删除;被他集借用的保留
    """
    with connect(db_path) as conn:
        row = _require_retrainable(conn, set_id)
        old_id = row["tokenizer_id"]
        names = [r["name"] for r in conn.execute(
            "SELECT name FROM training_set_items WHERE training_set_id=?", (set_id,)
        ).fetchall()]
    if not names:
        raise ValueError("训练集为空,无法重训分词器")

    if update:
        update(0, 3, f"BPE 重训中({len(names)} 条语料)")
    tok, stats = _train(names, vocab_size, max_seq_len, min_frequency)
    if update:
        update(2, 3, "写入分词器产物")

    tokenizers_dir.mkdir(parents=True, exist_ok=True)
    old_path = None
    with connect(db_path) as conn:
        row = _require_retrainable(conn, set_id)  # 训练期间状态可能变化,落库前复查
        cur = conn.execute(
            """INSERT INTO tokenizers(training_set_id, path, vocab_size, max_seq_len, min_frequency,
                                      stats_json, created_at)
               VALUES (?,?,?,?,?,?,?)""",
            (set_id, "", stats["vocab_size"], max_seq_len, min_frequency,
             json.dumps(stats, ensure_ascii=False), _now()),
        )
        new_id = cur.lastrowid
        path = tokenizers_dir / f"{new_id}.json"
        tok.save(str(path))  # 失败则整个事务回滚,旧分词器不受影响
        conn.execute("UPDATE tokenizers SET path=? WHERE id=?", (str(path), new_id))
        conn.execute(
            "UPDATE training_sets SET tokenizer_id=? WHERE id=?", (new_id, set_id)
        )
        old = conn.execute("SELECT * FROM tokenizers WHERE id=?", (old_id,)).fetchone()
        borrowed = conn.execute(
            "SELECT 1 FROM training_sets WHERE tokenizer_id=? AND id != ?", (old_id, set_id)
        ).fetchone()
        if old is not None and old["training_set_id"] == set_id and borrowed is None:
            conn.execute("DELETE FROM tokenizers WHERE id=?", (old_id,))
            old_path = old["path"]
    if old_path:  # 行已删,再清文件;文件残留无害,库引用一致优先
        Path(old_path).unlink(missing_ok=True)
    if update:
        update(3, 3, "完成")
    stats["tokenizer_id"] = new_id
    stats["old_deleted"] = old_path is not None
    return stats


def _require_retrainable(conn: sqlite3.Connection, set_id: int) -> sqlite3.Row:
    row = conn.execute("SELECT * FROM training_sets WHERE id=?", (set_id,)).fetchone()
    if row is None:
        raise ValueError(f"训练集不存在: {set_id}")
    if row["tokenizer_id"] is None:
        raise ValueError("训练集尚无分词器,请直接训练")
    if conn.execute(
        "SELECT 1 FROM models WHERE training_set_id=? LIMIT 1", (set_id,)
    ).fetchone():
        raise ValueError("训练集已有模型,重训会使模型失效,不可重训分词器")
    return row


def adopt_tokenizer(db_path: Path, set_id: int, tokenizer_id: int) -> None:
    """借用其他训练集的分词器;借用同样导致锁定。"""
    with connect(db_path) as conn:
        _require_trainable(conn, set_id)
        if not conn.execute("SELECT 1 FROM tokenizers WHERE id=?", (tokenizer_id,)).fetchone():
            raise TokenizerNotFoundError(f"分词器不存在: {tokenizer_id}")
        conn.execute(
            "UPDATE training_sets SET locked=1, tokenizer_id=? WHERE id=?", (tokenizer_id, set_id)
        )


def list_tokenizers(db_path: Path) -> list[dict]:
    with connect(db_path) as conn:
        rows = conn.execute(
            """SELECT t.id, t.training_set_id, s.name AS training_set_name,
                      t.vocab_size, t.max_seq_len, t.min_frequency, t.created_at
               FROM tokenizers t JOIN training_sets s ON s.id = t.training_set_id
               ORDER BY t.id"""
        ).fetchall()
        return [dict(r) for r in rows]


def get_tokenizer(db_path: Path, tokenizer_id: int) -> dict:
    with connect(db_path) as conn:
        row = conn.execute("SELECT * FROM tokenizers WHERE id=?", (tokenizer_id,)).fetchone()
        if row is None:
            raise TokenizerNotFoundError(f"分词器不存在: {tokenizer_id}")
        d = dict(row)
        d["stats"] = json.loads(d.pop("stats_json"))
        return d


def encode(db_path: Path, tokenizer_id: int, text: str) -> dict:
    """编码预览:返回 token id 序列与可读 token 序列。"""
    info = get_tokenizer(db_path, tokenizer_id)
    tok = Tokenizer.from_file(info["path"])
    enc = tok.encode(text)
    return {"ids": enc.ids, "tokens": enc.tokens}
