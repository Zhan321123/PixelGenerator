"""图片集服务:导入去重、改名、删索引、尺寸清理、留存集单删、GC。"""
import pytest

from server.config import ALL_SET_NAME
from server.core.dataset import sets
from server.core.training import trainsets
from tests.conftest import make_png, rgba_image


@pytest.fixture()
def set_id(db_path, images_dir) -> int:
    s = sets.create_set(db_path, "测试集")
    png_a = make_png(rgba_image((255, 0, 0, 255), size=16))
    png_b = make_png(rgba_image((0, 0, 255, 255), size=16))
    sets.import_batch(
        db_path, images_dir, ALL_SET_NAME, s["id"],
        [("red.png", png_a), ("blue.png", png_b), ("red_again.png", png_a)],
    )
    return s["id"]


def test_import_dedup(db_path, set_id):
    info = sets.list_items(db_path, set_id, 0, 50)
    assert info["total"] == 2  # 同图重名导入被去重
    names = sorted(i["name"] for i in info["items"])
    assert names == ["blue", "red"]


def test_all_set_retains_everything(db_path, set_id):
    all_sets = [s for s in sets.list_sets(db_path) if s["kind"] == "all"]
    assert len(all_sets) == 1
    assert all_sets[0]["name"] == ALL_SET_NAME
    assert all_sets[0]["count"] == 2


def test_rename_item(db_path, set_id):
    ref = sets.list_items(db_path, set_id, 0, 50)["items"][0]["ref"]
    sets.rename_item(db_path, set_id, ref, "Sprite_001 NEW!")
    item = sets.list_items(db_path, set_id, 0, 50)["items"][0]
    assert item["name"] == "sprite new"


@pytest.mark.parametrize(
    "raw, expected",
    [
        ("aaa_bbb_", "aaa bbb"),
        ("aaa_bbb_001", "aaa bbb"),  # 数字一并去除
        ("精灵 Sprite_001!!", "sprite"),
        ("A  B   C", "a b c"),  # 连续空格缩成一个
        ("001", ""),  # 纯数字/非拉丁名 → 空名
        ("截图", ""),
    ],
)
def test_normalize_name(raw, expected):
    assert sets.normalize_name(raw) == expected


def test_import_normalizes_name(db_path, images_dir):
    s = sets.create_set(db_path, "名称集")
    png = make_png(rgba_image((1, 2, 3, 255)))
    sets.import_batch(
        db_path, images_dir, ALL_SET_NAME, s["id"], [("精灵 Sprite_001!!.png", png)]
    )
    item = sets.list_items(db_path, s["id"], 0, 50)["items"][0]
    assert item["name"] == "sprite"


def test_search_items(db_path, set_id):
    hit = sets.list_items(db_path, set_id, 0, 50, q="red")
    assert hit["total"] == 1
    assert [i["name"] for i in hit["items"]] == ["red"]
    assert sets.list_items(db_path, set_id, 0, 50, q="不存在的")["total"] == 0
    # LIKE 通配符按字面处理,不放大匹配
    assert sets.list_items(db_path, set_id, 0, 50, q="%")["total"] == 0


def test_remove_item_only_removes_index(db_path, set_id):
    ref = sets.list_items(db_path, set_id, 0, 50)["items"][0]["ref"]
    sets.remove_item(db_path, set_id, ref)
    assert sets.list_items(db_path, set_id, 0, 50)["total"] == 1
    all_id = [s for s in sets.list_sets(db_path) if s["kind"] == "all"][0]["id"]
    assert sets.list_items(db_path, all_id, 0, 50)["total"] == 2  # 留存集仍持有


def test_delete_set_keeps_images(db_path, set_id):
    sets.delete_set(db_path, set_id)
    all_set = [s for s in sets.list_sets(db_path) if s["kind"] == "all"][0]
    assert all_set["count"] == 2


def test_delete_all_set_forbidden(db_path):
    all_id = [s for s in sets.list_sets(db_path) if s["kind"] == "all"][0]["id"]
    with pytest.raises(sets.SetKindError):
        sets.delete_set(db_path, all_id)


def test_gc_removes_unreferenced(db_path, images_dir, set_id):
    # 集内删一张 → 仅留存集持有 → GC 应连文件删除
    ref = sets.list_items(db_path, set_id, 0, 50)["items"][0]["ref"]
    sets.remove_item(db_path, set_id, ref)
    report = sets.gc(db_path, images_dir)
    assert report["removed"] == 1
    assert len(list(images_dir.glob("*/*.png"))) == 1
    # 再 GC 一次应无可清
    assert sets.gc(db_path, images_dir)["removed"] == 0


def test_import_rejects_bad_file(db_path, images_dir):
    s = sets.create_set(db_path, "坏图集")
    result = sets.import_batch(
        db_path, images_dir, ALL_SET_NAME, s["id"],
        [("broken.png", b"not png"), ("ok.png", make_png(rgba_image((1, 1, 1, 255))))],
    )
    assert result["failed"] == ["broken.png"]
    assert result["added"] == 1


# (w, h, s=16 时是否保留):保留 s×s 与一边恰为 s、宽高均为 s 整数倍的动态条
PRUNE_SPECS = [
    (16, 16, True),
    (32, 16, True),
    (16, 48, True),
    (32, 32, False),
    (16, 18, False),
    (8, 8, False),
]


@pytest.fixture()
def sized_set(db_path, images_dir) -> int:
    """导入 PRUNE_SPECS 各尺寸图片的普通集(颜色各异避免哈希去重)。"""
    s = sets.create_set(db_path, "尺寸集")
    files = [
        (f"{w}x{h}.png", make_png(rgba_image((10 + i, 20, 30, 255), size=(w, h))))
        for i, (w, h, _) in enumerate(PRUNE_SPECS)
    ]
    sets.import_batch(db_path, images_dir, ALL_SET_NAME, s["id"], files)
    return s["id"]


def _all_id(db_path) -> int:
    return [x for x in sets.list_sets(db_path) if x["kind"] == "all"][0]["id"]


def test_prune_by_size(db_path, sized_set):
    removed = sets.prune_by_size(db_path, sized_set, 16)
    assert removed == sum(1 for *_, keep in PRUNE_SPECS if not keep)
    remain = sets.list_items(db_path, sized_set, 0, 50)["items"]
    assert sorted((i["width"], i["height"]) for i in remain) == [(16, 16), (16, 48), (32, 16)]
    # 仅删索引:留存集仍持有全部
    assert sets.list_items(db_path, _all_id(db_path), 0, 50)["total"] == len(PRUNE_SPECS)


def test_prune_by_size_guards(db_path, sized_set):
    with pytest.raises(ValueError):
        sets.prune_by_size(db_path, sized_set, 0)
    with pytest.raises(sets.SetKindError):
        sets.prune_by_size(db_path, _all_id(db_path), 16)


def test_all_set_items_referenced_flag(db_path, set_id):
    all_id = _all_id(db_path)
    items = sets.list_items(db_path, all_id, 0, 50)["items"]
    assert len(items) == 2 and all(i["referenced"] for i in items)
    ref = items[0]["ref"]
    sets.remove_item(db_path, set_id, ref)
    flagged = {i["ref"]: i["referenced"] for i in sets.list_items(db_path, all_id, 0, 50)["items"]}
    assert flagged[ref] is False
    assert all(v for k, v in flagged.items() if k != ref)


def test_delete_unreferenced_image(db_path, images_dir, set_id):
    refs = [i["ref"] for i in sets.list_items(db_path, set_id, 0, 50)["items"]]
    victim = refs[0]
    # 被图片集引用 → 拒绝
    with pytest.raises(sets.ImageReferencedError):
        sets.delete_unreferenced_image(db_path, images_dir, victim)
    # 移出图片集后即未被引用 → 行与文件一起删
    sets.remove_item(db_path, set_id, victim)
    sets.delete_unreferenced_image(db_path, images_dir, victim)
    assert sets.list_items(db_path, _all_id(db_path), 0, 50)["total"] == 1
    assert len(list(images_dir.glob("*/*.png"))) == 1
    with pytest.raises(sets.SetNotFoundError):
        sets.delete_unreferenced_image(db_path, images_dir, victim)


def test_delete_image_blocked_by_training_set(db_path, images_dir, set_id):
    trainsets.create_set(db_path, "训练集", [set_id])
    ref = sets.list_items(db_path, set_id, 0, 50)["items"][0]["ref"]
    sets.remove_item(db_path, set_id, ref)  # 图片集不再引用,训练集仍引用
    with pytest.raises(sets.ImageReferencedError):
        sets.delete_unreferenced_image(db_path, images_dir, ref)
