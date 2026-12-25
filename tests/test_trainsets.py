"""训练集:建集(多图片集合并去重)、复制、锁定语义、增删改守卫。"""
import pytest

from server.config import ALL_SET_NAME
from server.core.dataset import sets as img_sets
from server.core.training import trainsets
from tests.conftest import make_png, rgba_image


@pytest.fixture()
def two_image_sets(db_path, images_dir):
    """两个图片集:sa 有红/蓝,sb 有蓝(异名)/绿 → 合并应去重且先到先得名字。"""
    red = make_png(rgba_image((255, 0, 0, 255), size=16))
    blue = make_png(rgba_image((0, 0, 255, 255), size=16))
    green = make_png(rgba_image((0, 255, 0, 255), size=16))
    sa = img_sets.create_set(db_path, "集A")["id"]
    img_sets.import_batch(db_path, images_dir, ALL_SET_NAME, sa,
                          [("red apple.png", red), ("blue sword.png", blue)])
    sb = img_sets.create_set(db_path, "集B")["id"]
    img_sets.import_batch(db_path, images_dir, ALL_SET_NAME, sb,
                          [("azure blade.png", blue), ("green gem.png", green)])
    return sa, sb


def test_create_merges_and_dedups(db_path, two_image_sets):
    sa, sb = two_image_sets
    ts = trainsets.create_set(db_path, "训练集", [sa, sb])
    assert ts["count"] == 3  # 蓝图跨集重复,只入一份
    names = sorted(i["name"] for i in trainsets.list_items(db_path, ts["id"], 0, 50)["items"])
    assert names == ["azure blade", "green gem", "red apple"] or \
           names == ["blue sword", "green gem", "red apple"]  # 取决于合并顺序
    # 顺序语义:sa 在前,蓝图应保留 sa 的名字
    items = trainsets.list_items(db_path, ts["id"], 0, 50)["items"]
    blue = [i for i in items if i["name"] in ("blue sword", "azure blade")][0]
    assert blue["name"] == "blue sword"


def test_merge_appends(db_path, two_image_sets):
    sa, sb = two_image_sets
    ts = trainsets.create_set(db_path, "训练集", [sa])
    assert ts["count"] == 2
    result = trainsets.merge_image_sets(db_path, ts["id"], [sb])
    assert result["added"] == 1  # 只有绿图是新的
    assert result["skipped"] == 1
    assert trainsets.list_items(db_path, ts["id"], 0, 50)["total"] == 3


def test_copy_only_copies_items(db_path, two_image_sets):
    sa, _ = two_image_sets
    ts = trainsets.create_set(db_path, "原", [sa])
    copied = trainsets.copy_set(db_path, ts["id"], "副本")
    assert copied["count"] == 2
    detail = trainsets.get_set(db_path, copied["id"])
    assert detail["tokenizer"] is None
    assert detail["locked"] is False


def test_rename_and_remove_item(db_path, two_image_sets):
    sa, _ = two_image_sets
    ts = trainsets.create_set(db_path, "训练集", [sa])
    ref = trainsets.list_items(db_path, ts["id"], 0, 50)["items"][0]["ref"]
    trainsets.rename_item(db_path, ts["id"], ref, "corrected caption")
    assert trainsets.list_items(db_path, ts["id"], 0, 50)["items"][0]["name"] == "corrected caption"
    trainsets.remove_item(db_path, ts["id"], ref)
    assert trainsets.list_items(db_path, ts["id"], 0, 50)["total"] == 1


def test_search_items(db_path, two_image_sets):
    sa, _ = two_image_sets
    ts = trainsets.create_set(db_path, "训练集", [sa])
    hit = trainsets.list_items(db_path, ts["id"], 0, 50, q="apple")
    assert hit["total"] == 1
    assert [i["name"] for i in hit["items"]] == ["red apple"]
    assert trainsets.list_items(db_path, ts["id"], 0, 50, q="%")["total"] == 0


def test_delete_unlocked_only(db_path, two_image_sets):
    sa, _ = two_image_sets
    ts = trainsets.create_set(db_path, "训练集", [sa])
    trainsets.delete_set(db_path, ts["id"])
    with pytest.raises(trainsets.TrainingSetNotFoundError):
        trainsets.get_set(db_path, ts["id"])


def test_image_delete_does_not_touch_training_set(db_path, images_dir, two_image_sets):
    """图片集里删索引不影响已复制的训练集快照。"""
    sa, _ = two_image_sets
    ts = trainsets.create_set(db_path, "训练集", [sa])
    for item in img_sets.list_items(db_path, sa, 0, 50)["items"]:
        img_sets.remove_item(db_path, sa, item["ref"])
    assert trainsets.list_items(db_path, ts["id"], 0, 50)["total"] == 2


def test_gc_respects_training_set_reference(db_path, images_dir, two_image_sets):
    """训练集引用的图片,图片集全删后 GC 也不得清理。"""
    sa, _ = two_image_sets
    trainsets.create_set(db_path, "训练集", [sa])
    for item in img_sets.list_items(db_path, sa, 0, 50)["items"]:
        img_sets.remove_item(db_path, sa, item["ref"])
    report = img_sets.gc(db_path, images_dir)
    assert report["removed"] == 0


def test_source_sets_snapshot(db_path, two_image_sets):
    """来源名称:创建写入、合并补充去重、复制带走。"""
    sa, sb = two_image_sets
    ts = trainsets.create_set(db_path, "训练集", [sa])
    assert trainsets.get_set(db_path, ts["id"])["source_sets"] == ["集A"]
    trainsets.merge_image_sets(db_path, ts["id"], [sb, sa])
    assert trainsets.get_set(db_path, ts["id"])["source_sets"] == ["集A", "集B"]
    copied = trainsets.copy_set(db_path, ts["id"], "副本")
    assert trainsets.get_set(db_path, copied["id"])["source_sets"] == ["集A", "集B"]


def test_detail_counts(db_path, two_image_sets):
    sa, _ = two_image_sets
    ts = trainsets.create_set(db_path, "训练集", [sa])
    detail = trainsets.get_set(db_path, ts["id"])
    assert detail["model_count"] == 0 and detail["ckpt_count"] == 0
