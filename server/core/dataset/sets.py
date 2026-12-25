"""图片集服务:集 CRUD、导入、改名、删索引、尺寸清理、GC。

- 所有图片物理留存于「所有图片」集(kind='all'),删除一律只删索引
- GC 清理:除留存集外无任何引用(图片集/训练集)的图片,连文件一起删
- 留存集单张删除同 GC 语义:仅未被引用的图片可真删除
"""
import re
import sqlite3
from datetime import datetime, timezone
from pathlib import Path

from ...db import connect, like_escape, migrate
from . import images as img_store

_NAME_NON_ALPHA = re.compile(r"[^a-zA-Z]+")


def normalize_name(name: str) -> str:
    """名称规范化:连续非字母(含数字)序列压缩为一个空格,转小写。"""
    return _NAME_NON_ALPHA.sub(" ", name).strip().lower()


def init_storage(db_path: Path, all_set_name: str) -> None:
    """存储初始化:建 schema + 确保留存集存在(应用启动与测试共用的不变量)。"""
    migrate(db_path)
    ensure_all_set(db_path, all_set_name)


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


class SetNotFoundError(Exception):
    pass


class SetKindError(Exception):
    """集合类型不允许该操作。"""


class ImageReferencedError(Exception):
    """图片仍被图片集/训练集引用,不可真删除。"""


def _ensure_all_set(conn: sqlite3.Connection, all_set_name: str) -> int:
    row = conn.execute("SELECT id FROM image_sets WHERE kind='all'").fetchone()
    if row:
        return row["id"]
    cur = conn.execute(
        "INSERT INTO image_sets(name, kind, created_at) VALUES (?, 'all', ?)",
        (all_set_name, _now()),
    )
    return cur.lastrowid


def ensure_all_set(db_path: Path, all_set_name: str) -> int:
    with connect(db_path) as conn:
        return _ensure_all_set(conn, all_set_name)


def _get(conn: sqlite3.Connection, set_id: int) -> sqlite3.Row:
    row = conn.execute("SELECT * FROM image_sets WHERE id=?", (set_id,)).fetchone()
    if row is None:
        raise SetNotFoundError(f"图片集不存在: {set_id}")
    return row


def get_set(db_path: Path, set_id: int) -> dict:
    with connect(db_path) as conn:
        return dict(_get(conn, set_id))


def list_sets(db_path: Path) -> list[dict]:
    with connect(db_path) as conn:
        rows = conn.execute(
            """SELECT s.id, s.name, s.kind, COUNT(i.image_ref) AS count
               FROM image_sets s LEFT JOIN image_set_items i ON i.set_id = s.id
               GROUP BY s.id
               ORDER BY CASE s.kind WHEN 'all' THEN 0 WHEN 'preset' THEN 2 ELSE 1 END, s.id"""
        ).fetchall()
        return [dict(r) for r in rows]


def create_set(db_path: Path, name: str) -> dict:
    name = name.strip()
    if not name:
        raise ValueError("图片集名称不能为空")
    with connect(db_path) as conn:
        cur = conn.execute(
            "INSERT INTO image_sets(name, kind, created_at) VALUES (?, 'normal', ?)",
            (name, _now()),
        )
        return {"id": cur.lastrowid, "name": name, "kind": "normal", "count": 0}


def delete_set(db_path: Path, set_id: int) -> None:
    """删除集(仅删索引与集本身,图片由留存集继续持有)。"""
    with connect(db_path) as conn:
        row = _get(conn, set_id)
        if row["kind"] != "normal":
            raise SetKindError("仅普通图片集可删除")
        conn.execute("DELETE FROM image_sets WHERE id=?", (set_id,))


# 留存集条目附带:除本集外是否仍被引用(图片集/训练集),用于单删入口显隐
_REF_FLAG_SELECT = """, (EXISTS(SELECT 1 FROM image_set_items i2
                                WHERE i2.image_ref=g.ref AND i2.set_id != ?)
                         OR EXISTS(SELECT 1 FROM training_set_items t
                                   WHERE t.image_ref=g.ref)) AS referenced"""


def list_items(db_path: Path, set_id: int, offset: int, limit: int, q: str = "") -> dict:
    """分页取条目:子查询走覆盖索引(idx_isi_set_added)先截断,images 仅 JOIN 本页。
    留存集(kind='all')条目附带 referenced 标记。"""
    with connect(db_path) as conn:
        st = _get(conn, set_id)
        where, params = "WHERE set_id=?", [set_id]
        if q:
            where += " AND name LIKE ? ESCAPE '\\'"
            params.append(f"%{like_escape(q)}%")
        total = conn.execute(
            f"SELECT COUNT(*) AS c FROM image_set_items {where}", params
        ).fetchone()["c"]
        is_all = st["kind"] == "all"
        sel = _REF_FLAG_SELECT if is_all else ""
        rows = conn.execute(
            f"""SELECT p.ref, p.name, g.width, g.height, g.mode{sel}
               FROM (SELECT image_ref AS ref, name, added_at FROM image_set_items
                     {where} ORDER BY added_at, image_ref LIMIT ? OFFSET ?) p
               JOIN images g ON g.ref = p.ref ORDER BY p.added_at, p.ref""",
            (*([set_id] if is_all else []), *params, limit, offset),
        ).fetchall()
        items = []
        for r in rows:
            d = dict(r)
            if is_all:
                d["referenced"] = bool(d["referenced"])
            items.append(d)
        return {"total": total, "items": items}


def _add_to_set(conn: sqlite3.Connection, set_id: int, ref: str, name: str) -> bool:
    cur = conn.execute(
        "INSERT OR IGNORE INTO image_set_items(set_id, image_ref, name, added_at) VALUES (?,?,?,?)",
        (set_id, ref, name, _now()),
    )
    return cur.rowcount > 0


def _register_image(
    conn: sqlite3.Connection,
    images_dir: Path,
    data: bytes,
    img,
    ref: str,
) -> None:
    """图片物理落盘 + images 表登记(幂等)。"""
    if conn.execute("SELECT 1 FROM images WHERE ref=?", (ref,)).fetchone():
        return
    rel = img_store.store(images_dir, data, ref)
    conn.execute(
        "INSERT INTO images(ref, source, path, width, height, mode, created_at) VALUES (?,?,?,?,?,?,?)",
        (ref, "cas", rel.as_posix(), img.width, img.height, img.mode, _now()),
    )


def import_batch(
    db_path: Path,
    images_dir: Path,
    all_set_name: str,
    set_id: int,
    files: list[tuple[str, bytes]],
) -> dict:
    """一批导入:逐张解码、像素哈希去重、同时登记进目标集与留存集。"""
    with connect(db_path) as conn:
        row = _get(conn, set_id)
        if row["kind"] != "normal":
            raise SetKindError("仅普通图片集可导入")
        all_id = _ensure_all_set(conn, all_set_name)
        added = duplicated = 0
        failed: list[str] = []
        for filename, data in files:
            try:
                img = img_store.decode_png(data)
            except img_store.BadImageError:
                failed.append(filename)
                continue
            ref = img_store.pixel_ref(img)
            _register_image(conn, images_dir, data, img, ref)
            stem = filename.rsplit(".", 1)[0] if "." in filename else filename
            name = normalize_name(stem)
            _add_to_set(conn, all_id, ref, name)
            if _add_to_set(conn, set_id, ref, name):
                added += 1
            else:
                duplicated += 1
        return {"added": added, "duplicated": duplicated, "failed": failed}


def rename_item(db_path: Path, set_id: int, ref: str, name: str) -> None:
    name = normalize_name(name)
    with connect(db_path) as conn:
        _get(conn, set_id)
        cur = conn.execute(
            "UPDATE image_set_items SET name=? WHERE set_id=? AND image_ref=?",
            (name, set_id, ref),
        )
        if cur.rowcount == 0:
            raise SetNotFoundError(f"图片不在该集中: {ref}")


def remove_item(db_path: Path, set_id: int, ref: str) -> None:
    """删索引(不删原图;留存集仍持有)。"""
    with connect(db_path) as conn:
        _get(conn, set_id)
        cur = conn.execute(
            "DELETE FROM image_set_items WHERE set_id=? AND image_ref=?", (set_id, ref)
        )
        if cur.rowcount == 0:
            raise SetNotFoundError(f"图片不在该集中: {ref}")


def prune_by_size(db_path: Path, set_id: int, size: int) -> int:
    """删除非特定尺寸的条目(仅删索引):保留 s×s 及一边恰为 s、宽高均为 s 整数倍的图
    (s×ns/ns×s);纯维度判断,与 cleaned 标记无关。返回删除条数。"""
    if size < 1:
        raise ValueError("尺寸必须为正整数")
    with connect(db_path) as conn:
        row = _get(conn, set_id)
        if row["kind"] != "normal":
            raise SetKindError("仅普通图片集可按尺寸清理")
        cur = conn.execute(
            """DELETE FROM image_set_items
               WHERE set_id=? AND image_ref IN (
                 SELECT ref FROM images
                 WHERE NOT (width % ? = 0 AND height % ? = 0 AND (width = ? OR height = ?)))""",
            (set_id, size, size, size, size),
        )
        return cur.rowcount


def _referenced(conn: sqlite3.Connection, ref: str) -> bool:
    """除留存集外,图片是否仍被图片集/训练集引用。"""
    all_row = conn.execute("SELECT id FROM image_sets WHERE kind='all'").fetchone()
    all_id = all_row["id"] if all_row else -1
    if conn.execute(
        "SELECT 1 FROM image_set_items WHERE image_ref=? AND set_id != ?", (ref, all_id)
    ).fetchone():
        return True
    return (
        conn.execute("SELECT 1 FROM training_set_items WHERE image_ref=?", (ref,)).fetchone()
        is not None
    )


def delete_unreferenced_image(db_path: Path, images_dir: Path, ref: str) -> None:
    """留存集单张真删除:未被引用才允许,连行(级联删索引)带文件一起删。"""
    with connect(db_path) as conn:
        row = conn.execute("SELECT source, path FROM images WHERE ref=?", (ref,)).fetchone()
        if row is None:
            raise SetNotFoundError(f"图片不存在: {ref}")
        if row["source"] != "cas":
            raise SetKindError("仅可删除导入图片")
        if _referenced(conn, ref):
            raise ImageReferencedError(f"图片仍被引用,无法删除: {ref}")
        conn.execute("DELETE FROM images WHERE ref=?", (ref,))
        img_store.remove(images_dir, Path(row["path"]))


def gc(
    db_path: Path,
    images_dir: Path,
    update=None,
) -> dict:
    """清理未被引用的图片:仅被留存集持有(或无任何集持有)的图片连文件删除;
    顺带清扫库中没有记录、遗留在磁盘上的孤儿文件(如导入中途崩溃)。"""
    with connect(db_path) as conn:
        all_row = conn.execute("SELECT id FROM image_sets WHERE kind='all'").fetchone()
        all_id = all_row["id"] if all_row else -1
        rows = conn.execute(
            """SELECT g.ref, g.path FROM images g
               WHERE g.source='cas'
                 AND NOT EXISTS (SELECT 1 FROM image_set_items i
                                 WHERE i.image_ref=g.ref AND i.set_id != ?)
                 AND NOT EXISTS (SELECT 1 FROM training_set_items t
                                 WHERE t.image_ref=g.ref)""",
            (all_id,),
        ).fetchall()
        known_paths = {
            r["path"] for r in conn.execute("SELECT path FROM images WHERE source='cas'")
        }
        removed = 0
        total = len(rows)
        for i, row in enumerate(rows):
            conn.execute("DELETE FROM images WHERE ref=?", (row["ref"],))  # 级联删各集索引
            img_store.remove(images_dir, Path(row["path"]))
            removed += 1
            if update:
                update(i + 1, total + 1, row["ref"])
        orphans = 0
        for f in images_dir.glob("*/*.png"):
            rel = f.relative_to(images_dir).as_posix()
            if rel not in known_paths:
                img_store.remove(images_dir, Path(rel))
                orphans += 1
        if update:
            update(total + 1, total + 1, "")
        return {"removed": removed, "orphan_files": orphans}
