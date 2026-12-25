"""自动清洗:删除类规则只删索引;修改类规则(脏透明)生成新图并换指向,不动原图。

规则(design.md):
- mode   颜色模式非 P/RGBA → 非正常图
- shape  非方形且非方形动态图(w, w*n)/(h*n, h)
- gray   冒牌灰度图:模式彩色但画面纯灰
- solid  纯色图:有效像素只有一种颜色
- dirty  脏透明:A=0 但 RGB≠0 → RGB 置 0,生成新图

全部为图片固有属性且 ref 是内容哈希:通过全规则清洗的图打 cleaned 标记,
之后任何清洗(含其他集/再导入)直接跳过;部分规则运行不打标。
"""
import sqlite3
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
from PIL import Image

from ...db import connect
from . import images as img_store

RULES = ["mode", "shape", "gray", "solid", "dirty"]
PIXEL_RULES = {"gray", "solid", "dirty"}  # 需要解码像素的规则,一次解码合并计算


def analyze(img: Image.Image) -> dict:
    """单趟像素分析:是否纯灰、是否纯色、是否脏透明。"""
    rgba = np.asarray(img.convert("RGBA"), dtype=np.uint8)
    alpha = rgba[..., 3]
    opaque = rgba[alpha > 0]
    if len(opaque) == 0:  # 全透明 = 无内容,视为纯色
        gray, solid = False, True
    else:
        rgb = opaque[:, :3]
        gray = bool((rgb[:, 0] == rgb[:, 1]).all() and (rgb[:, 1] == rgb[:, 2]).all())
        solid = len(np.unique(rgb, axis=0)) == 1
    dirty = bool(((alpha == 0) & rgba[..., :3].any(axis=2)).any())
    return {"gray": gray, "solid": solid, "dirty": dirty}


def fix_dirty(img: Image.Image) -> Image.Image:
    """脏透明修复:A=0 处 RGB 置 0,输出干净 RGBA 图。"""
    rgba = np.asarray(img.convert("RGBA"), dtype=np.uint8).copy()
    rgba[rgba[..., 3] == 0, :3] = 0
    return Image.fromarray(rgba, "RGBA")


def _is_square_strip(width: int, height: int) -> bool:
    """方形或方形帧动态图(一边为另一边整数倍)。"""
    return width % height == 0 or height % width == 0


def _remove_item(conn: sqlite3.Connection, set_id: int, ref: str) -> None:
    conn.execute("DELETE FROM image_set_items WHERE set_id=? AND image_ref=?", (set_id, ref))


def _replace_item_image(
    conn: sqlite3.Connection, set_id: int, old_ref: str, new_ref: str, name: str
) -> None:
    """集内条目改指新图;新图已在集内则直接删旧条目(去重合并)。"""
    _remove_item(conn, set_id, old_ref)
    conn.execute(
        "INSERT OR IGNORE INTO image_set_items(set_id, image_ref, name, added_at) VALUES (?,?,?,?)",
        (set_id, new_ref, name, _now()),
    )


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def clean_set(
    db_path: Path,
    images_dir: Path,
    set_id: int,
    rules: list[str] | None = None,
    update=None,
) -> dict:
    active = set(rules or RULES)
    unknown = active - set(RULES)
    if unknown:
        raise ValueError(f"未知清洗规则: {sorted(unknown)}")
    full = active == set(RULES)  # 仅全规则运行打 cleaned 标记

    report = {r: 0 for r in RULES}
    report["scanned"] = 0
    report["skipped"] = 0

    with connect(db_path) as conn:
        row = conn.execute("SELECT kind FROM image_sets WHERE id=?", (set_id,)).fetchone()
        if row is None:
            raise ValueError(f"图片集不存在: {set_id}")
        if row["kind"] != "normal":
            raise ValueError("仅普通图片集可清洗")
        all_id = conn.execute("SELECT id FROM image_sets WHERE kind='all'").fetchone()["id"]
        items = conn.execute(
            """SELECT i.image_ref AS ref, i.name, g.width, g.height, g.mode, g.path, g.cleaned
               FROM image_set_items i JOIN images g ON g.ref = i.image_ref
               WHERE i.set_id=?""",
            (set_id,),
        ).fetchall()
        total = len(items)
        need_pixels = bool(active & PIXEL_RULES)

        for idx, it in enumerate(items):
            report["scanned"] += 1
            ref, name = it["ref"], it["name"]

            if it["cleaned"]:
                report["skipped"] += 1
            elif "mode" in active and it["mode"] not in ("P", "RGBA"):
                _remove_item(conn, set_id, ref)
                report["mode"] += 1
            elif "shape" in active and not _is_square_strip(it["width"], it["height"]):
                _remove_item(conn, set_id, ref)
                report["shape"] += 1
            elif need_pixels:
                img = Image.open(images_dir / it["path"])
                img.load()
                info = analyze(img)
                if "gray" in active and info["gray"]:
                    _remove_item(conn, set_id, ref)
                    report["gray"] += 1
                elif "solid" in active and info["solid"]:
                    _remove_item(conn, set_id, ref)
                    report["solid"] += 1
                elif "dirty" in active and info["dirty"]:
                    fixed = fix_dirty(img)
                    new_ref = img_store.pixel_ref(fixed)
                    if not conn.execute(
                        "SELECT 1 FROM images WHERE ref=?", (new_ref,)
                    ).fetchone():
                        rel = img_store.store(
                            images_dir, img_store.encode_png(fixed), new_ref
                        )
                        conn.execute(
                            "INSERT INTO images(ref, source, path, width, height, mode, created_at)"
                            " VALUES (?,?,?,?,?,?,?)",
                            (new_ref, "cas", rel.as_posix(), fixed.width, fixed.height, "RGBA",
                             _now()),
                        )
                    if full:
                        # 走到 dirty 分支即原图已过 mode/shape/gray/solid,修复图全规则干净
                        conn.execute("UPDATE images SET cleaned=1 WHERE ref=?", (new_ref,))
                    conn.execute(
                        "INSERT OR IGNORE INTO image_set_items(set_id, image_ref, name, added_at)"
                        " VALUES (?,?,?,?)",
                        (all_id, new_ref, name, _now()),
                    )
                    _replace_item_image(conn, set_id, ref, new_ref, name)
                    report["dirty"] += 1
                elif full:
                    conn.execute("UPDATE images SET cleaned=1 WHERE ref=?", (ref,))
            if update:
                update(idx + 1, total, name)
    return report
