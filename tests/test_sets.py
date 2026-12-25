"""图片集服务:导入去重、改名、删索引、留存集语义、GC。"""
import pytest

from server.config import ALL_SET_NAME
from server.core.dataset import sets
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
