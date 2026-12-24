"""自动清洗:五条规则逐一验证 + 脏透明修复产新图 + cleaned 标记。"""
import numpy as np
import pytest

from server.config import ALL_SET_NAME
from server.core.dataset import cleaning, images as img_store, sets
from server.db import connect
from tests.conftest import make_png, rgba_image


def _import(db_path, images_dir, name: str, png: bytes) -> int:
    """建一个只含一张图的集,返回 set_id。"""
    s = sets.create_set(db_path, f"集-{name}")
    sets.import_batch(db_path, images_dir, ALL_SET_NAME, s["id"], [(name, png)])
    return s["id"]


def _clean(db_path, images_dir, set_id, **kw) -> dict:
    return cleaning.clean_set(db_path, images_dir, set_id, **kw)


def _ok_png() -> bytes:
    """能通过全部规则的图:方形、非纯灰、非纯色、无脏透明。"""
    img = rgba_image((200, 100, 50, 255))
    img[0, 0] = [10, 200, 30, 255]  # 第二个非灰颜色,打破纯色
    return make_png(img)


def _cleaned(db_path, ref: str) -> int:
    with connect(db_path) as conn:
        return conn.execute("SELECT cleaned FROM images WHERE ref=?", (ref,)).fetchone()["cleaned"]


def test_rule_mode(db_path, images_dir):
    sid = _import(db_path, images_dir, "gray.png",
                  make_png(np.zeros((16, 16), dtype=np.uint8), "L"))
    report = _clean(db_path, images_dir, sid)
    assert report["mode"] == 1
    assert sets.list_items(db_path, sid, 0, 50)["total"] == 0


def test_rule_shape(db_path, images_dir):
    bad = _import(db_path, images_dir, "rect.png",
                  make_png(rgba_image((1, 2, 3, 255), size=16)[:12]))  # 16x12 非方非条
    report = _clean(db_path, images_dir, bad, rules=["shape"])
    assert report["shape"] == 1

    strip = _import(db_path, images_dir, "strip.png",
                    make_png(np.full((48, 16, 4), [1, 2, 3, 255], dtype=np.uint8)))  # 16x48 竖条
    report2 = _clean(db_path, images_dir, strip, rules=["shape"])
    assert report2["shape"] == 0


def test_rule_gray(db_path, images_dir):
    pixels = rgba_image((128, 128, 128, 255))
    pixels[0, 0] = [0, 0, 0, 0]  # 一个透明像素仍是灰图
    sid = _import(db_path, images_dir, "gray.png", make_png(pixels))
    report = _clean(db_path, images_dir, sid, rules=["gray"])
    assert report["gray"] == 1


def test_rule_solid(db_path, images_dir):
    sid = _import(db_path, images_dir, "solid.png",
                  make_png(rgba_image((200, 100, 50, 255))))
    report = _clean(db_path, images_dir, sid, rules=["solid"])
    assert report["solid"] == 1
    # 全透明图视为纯色
    sid2 = _import(db_path, images_dir, "blank.png",
                   make_png(rgba_image((0, 0, 0, 0))))
    assert _clean(db_path, images_dir, sid2, rules=["solid"])["solid"] == 1


def test_rule_dirty_creates_new_image(db_path, images_dir):
    pixels = rgba_image((10, 20, 30, 255))
    pixels[0, 0] = [99, 99, 99, 0]  # 脏透明:A=0 但 RGB≠0
    sid = _import(db_path, images_dir, "dirty.png", make_png(pixels))
    old_ref = sets.list_items(db_path, sid, 0, 50)["items"][0]["ref"]

    report = _clean(db_path, images_dir, sid, rules=["dirty"])
    assert report["dirty"] == 1

    items = sets.list_items(db_path, sid, 0, 50)["items"]
    assert len(items) == 1
    new_ref = items[0]["ref"]
    assert new_ref != old_ref  # 改指新图

    # 新图透明处 RGB 已置 0
    with connect(db_path) as conn:
        path = conn.execute("SELECT path FROM images WHERE ref=?", (new_ref,)).fetchone()["path"]
    arr = np.asarray(img_store.decode_png((images_dir / path).read_bytes()).convert("RGBA"))
    assert tuple(arr[0, 0]) == (0, 0, 0, 0)

    # 旧图仍由留存集持有
    all_id = [s for s in sets.list_sets(db_path) if s["kind"] == "all"][0]["id"]
    all_refs = {i["ref"] for i in sets.list_items(db_path, all_id, 0, 50)["items"]}
    assert {old_ref, new_ref} <= all_refs


def test_clean_normal_set_only(db_path, images_dir):
    all_id = [s for s in sets.list_sets(db_path) if s["kind"] == "all"][0]["id"]
    with pytest.raises(ValueError):
        _clean(db_path, images_dir, all_id)


def test_unknown_rule_rejected(db_path, images_dir):
    s = sets.create_set(db_path, "x")
    with pytest.raises(ValueError):
        _clean(db_path, images_dir, s["id"], rules=["nope"])


def test_full_clean_marks_and_skips(db_path, images_dir):
    sid = _import(db_path, images_dir, "ok.png", _ok_png())
    ref = sets.list_items(db_path, sid, 0, 50)["items"][0]["ref"]

    report = _clean(db_path, images_dir, sid)
    assert report["skipped"] == 0
    assert _cleaned(db_path, ref) == 1

    # 二次清洗:已打标直接跳过,且不再触发任何规则
    report2 = _clean(db_path, images_dir, sid)
    assert report2["skipped"] == 1
    assert all(report2[r] == 0 for r in cleaning.RULES)


def test_partial_clean_not_marked(db_path, images_dir):
    sid = _import(db_path, images_dir, "ok.png", _ok_png())
    ref = sets.list_items(db_path, sid, 0, 50)["items"][0]["ref"]
    _clean(db_path, images_dir, sid, rules=["gray", "solid"])
    assert _cleaned(db_path, ref) == 0


def test_dirty_fixed_image_marked_cleaned(db_path, images_dir):
    pixels = rgba_image((10, 20, 30, 255))
    pixels[0, 0] = [99, 99, 99, 0]      # 脏透明:A=0 但 RGB≠0
    pixels[0, 1] = [200, 100, 50, 255]  # 第二个非灰颜色,避免被 gray/solid 先删
    sid = _import(db_path, images_dir, "dirty.png", make_png(pixels))

    _clean(db_path, images_dir, sid)  # 全规则
    new_ref = sets.list_items(db_path, sid, 0, 50)["items"][0]["ref"]
    assert _cleaned(db_path, new_ref) == 1  # 修复图天然干净,直接打标
