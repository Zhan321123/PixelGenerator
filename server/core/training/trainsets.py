"""训练集服务:多图片集选图(复制索引快照)、锁定、复制、增删改。

- 创建/合并即把图片集当下的 (image_ref, name) 复制进来,之后与图片集互不影响
- 训练过 tokenizer 或模型后锁定,条目不可再增删改(保证训练产物可复现)
"""
import sqlite3
from datetime import datetime, timezone
from pathlib import Path

from ...db import connect


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


class TrainingSetNotFoundError(Exception):
    pass


class LockedError(Exception):
    """训练集已锁定,禁止增删改。"""


def _get(conn: sqlite3.Connection, set_id: int) -> sqlite3.Row:
    row = conn.execute("SELECT * FROM training_sets WHERE id=?", (set_id,)).fetchone()
    if row is None:
        raise TrainingSetNotFoundError(f"训练集不存在: {set_id}")
    return row


def _require_unlocked(conn: sqlite3.Connection, set_id: int) -> sqlite3.Row:
    row = _get(conn, set_id)
    if row["locked"]:
        raise LockedError("训练集已锁定(已训练分词器/模型),禁止增删改")
    return row


def get_set(db_path: Path, set_id: int) -> dict:
    with connect(db_path) as conn:
        return _detail(conn, _get(conn, set_id))


def _detail(conn: sqlite3.Connection, row: sqlite3.Row) -> dict:
    d = dict(row)
    d["locked"] = bool(d["locked"])
    d["count"] = conn.execute(
        "SELECT COUNT(*) AS c FROM training_set_items WHERE training_set_id=?", (d["id"],)
    ).fetchone()["c"]
    tok = conn.execute(
        "SELECT id, vocab_size, max_seq_len, min_frequency, created_at FROM tokenizers WHERE id=?",
        (d["tokenizer_id"],),
    ).fetchone() if d["tokenizer_id"] else None
    d["tokenizer"] = dict(tok) if tok else None
    return d


def list_sets(db_path: Path) -> list[dict]:
    with connect(db_path) as conn:
        rows = conn.execute(
            """SELECT t.id, t.name, t.locked, t.tokenizer_id,
                      COUNT(i.image_ref) AS count,
                      (SELECT COUNT(*) FROM models m WHERE m.training_set_id = t.id) AS model_count
               FROM training_sets t LEFT JOIN training_set_items i ON i.training_set_id = t.id
               GROUP BY t.id ORDER BY t.id"""
        ).fetchall()
        return [{**dict(r), "locked": bool(r["locked"])} for r in rows]


def _copy_items_from_image_sets(
    conn: sqlite3.Connection, training_set_id: int, image_set_ids: list[int]
) -> tuple[int, int]:
    """按给定顺序合并多个图片集的索引;跨集重复图先到先得(保留先到的名字)。
    返回 (新增数, 来源总条目数)。"""
    added = 0
    source_total = 0
    for sid in image_set_ids:
        exists = conn.execute(
            "SELECT 1 FROM image_sets WHERE id=? AND kind != 'all'", (sid,)
        ).fetchone()
        if not exists:
            raise ValueError(f"图片集不存在或不可作为来源: {sid}")
        source_total += conn.execute(
            "SELECT COUNT(*) AS c FROM image_set_items WHERE set_id=?", (sid,)
        ).fetchone()["c"]
        cur = conn.execute(
            """INSERT OR IGNORE INTO training_set_items(training_set_id, image_ref, name)
               SELECT ?, image_ref, name FROM image_set_items WHERE set_id=?""",
            (training_set_id, sid),
        )
        added += cur.rowcount
    return added, source_total


def create_set(db_path: Path, name: str, image_set_ids: list[int]) -> dict:
    name = name.strip()
    if not name:
        raise ValueError("训练集名称不能为空")
    if not image_set_ids:
        raise ValueError("至少选定一个图片集")
    with connect(db_path) as conn:
        cur = conn.execute(
            "INSERT INTO training_sets(name, locked, created_at) VALUES (?, 0, ?)",
            (name, _now()),
        )
        set_id = cur.lastrowid
        added, _ = _copy_items_from_image_sets(conn, set_id, image_set_ids)
        return {"id": set_id, "name": name, "locked": False, "count": added}


def copy_set(db_path: Path, set_id: int, name: str) -> dict:
    """复制训练集:仅复制图片索引,不带 tokenizer/模型。"""
    name = name.strip()
    if not name:
        raise ValueError("训练集名称不能为空")
    with connect(db_path) as conn:
        _get(conn, set_id)
        cur = conn.execute(
            "INSERT INTO training_sets(name, locked, created_at) VALUES (?, 0, ?)",
            (name, _now()),
        )
        new_id = cur.lastrowid
        conn.execute(
            """INSERT INTO training_set_items(training_set_id, image_ref, name)
               SELECT ?, image_ref, name FROM training_set_items WHERE training_set_id=?""",
            (new_id, set_id),
        )
        count = conn.execute(
            "SELECT COUNT(*) AS c FROM training_set_items WHERE training_set_id=?", (new_id,)
        ).fetchone()["c"]
        return {"id": new_id, "name": name, "locked": False, "count": count}


def merge_image_sets(db_path: Path, set_id: int, image_set_ids: list[int]) -> dict:
    """追加合并图片集(仅未锁定)。返回新增/已存在跳过计数。"""
    if not image_set_ids:
        raise ValueError("至少选定一个图片集")
    with connect(db_path) as conn:
        _require_unlocked(conn, set_id)
        added, source_total = _copy_items_from_image_sets(conn, set_id, image_set_ids)
        return {"added": added, "skipped": source_total - added}


def list_items(db_path: Path, set_id: int, offset: int, limit: int) -> dict:
    with connect(db_path) as conn:
        _get(conn, set_id)
        total = conn.execute(
            "SELECT COUNT(*) AS c FROM training_set_items WHERE training_set_id=?", (set_id,)
        ).fetchone()["c"]
        rows = conn.execute(
            """SELECT i.image_ref AS ref, i.name, g.width, g.height, g.mode
               FROM training_set_items i JOIN images g ON g.ref = i.image_ref
               WHERE i.training_set_id=? ORDER BY i.rowid LIMIT ? OFFSET ?""",
            (set_id, limit, offset),
        ).fetchall()
        return {"total": total, "items": [dict(r) for r in rows]}


def rename_item(db_path: Path, set_id: int, ref: str, name: str) -> None:
    """改标注(caption):训练集内的名字即训练语料。"""
    with connect(db_path) as conn:
        _require_unlocked(conn, set_id)
        cur = conn.execute(
            "UPDATE training_set_items SET name=? WHERE training_set_id=? AND image_ref=?",
            (name, set_id, ref),
        )
        if cur.rowcount == 0:
            raise TrainingSetNotFoundError(f"图片不在该训练集中: {ref}")


def remove_item(db_path: Path, set_id: int, ref: str) -> None:
    with connect(db_path) as conn:
        _require_unlocked(conn, set_id)
        cur = conn.execute(
            "DELETE FROM training_set_items WHERE training_set_id=? AND image_ref=?",
            (set_id, ref),
        )
        if cur.rowcount == 0:
            raise TrainingSetNotFoundError(f"图片不在该训练集中: {ref}")


def delete_set(db_path: Path, set_id: int) -> None:
    """删除训练集(仅未锁定;已锁定说明有训练产物,禁止删除)。"""
    with connect(db_path) as conn:
        _require_unlocked(conn, set_id)
        conn.execute("DELETE FROM training_sets WHERE id=?", (set_id,))


def all_names(db_path: Path, set_id: int) -> list[str]:
    """训练集全部标注(tokenizer 训练语料)。"""
    with connect(db_path) as conn:
        _get(conn, set_id)
        rows = conn.execute(
            "SELECT name FROM training_set_items WHERE training_set_id=?", (set_id,)
        ).fetchall()
        return [r["name"] for r in rows]
