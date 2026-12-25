"""分词器:训练产物/统计/特殊token/截断、借用、锁定联动。"""
import pytest

from server.config import ALL_SET_NAME
from server.core.dataset import sets as img_sets
from server.core.training import tokenizer, trainsets
from tests.conftest import make_png, rgba_image

CAPTIONS = ["fire sword", "ice sword", "fire gem", "golden apple", "fire sword"]  # 含重复


@pytest.fixture()
def training_set(db_path, images_dir) -> int:
    """5 张图的训练集,标注见 CAPTIONS。"""
    sid = img_sets.create_set(db_path, "图源")["id"]
    files = [(f"{c}.png", make_png(rgba_image((i * 40, 0, 0, 255), size=16)))
             for i, c in enumerate(CAPTIONS)]
    img_sets.import_batch(db_path, images_dir, ALL_SET_NAME, sid, files)
    # 名字被文件名(width)覆盖,重训 caption 用导入文件名即可;这里文件名已是 caption
    ts = trainsets.create_set(db_path, "训练集", [sid])
    return ts["id"]


def test_train_and_stats(db_path, tmp_path, training_set):
    tok_dir = tmp_path / "tokenizers"
    stats = tokenizer.train_for_set(db_path, tok_dir, training_set,
                                    vocab_size=256, max_seq_len=6, min_frequency=1)
    assert stats["caption_count"] == 5
    assert stats["vocab_size"] <= 256
    assert stats["truncation_rate"] == 0.0  # 短 caption 不截断
    assert stats["empty_captions"] == 0
    assert stats["top_tokens"]  # 有词频报告
    assert (tok_dir / f"{stats['tokenizer_id']}.json").exists()

    detail = trainsets.get_set(db_path, training_set)
    assert detail["locked"] is True  # 训练后锁定
    assert detail["tokenizer"]["id"] == stats["tokenizer_id"]


def test_special_tokens_and_encode(db_path, tmp_path, training_set):
    tok_dir = tmp_path / "tokenizers"
    stats = tokenizer.train_for_set(db_path, tok_dir, training_set,
                                    vocab_size=256, max_seq_len=6, min_frequency=1)
    enc = tokenizer.encode(db_path, stats["tokenizer_id"], "fire sword")
    assert enc["tokens"][0] == "<|bos|>" and enc["tokens"][-1] == "<|eos|>"
    assert len(enc["ids"]) == len(enc["tokens"])


def test_truncation_report(db_path, tmp_path, training_set):
    # max_seq_len=3:bos+eos+1 词,两个词的 caption 必然截断
    stats = tokenizer.train_for_set(db_path, tmp_path / "tok", training_set,
                                    vocab_size=256, max_seq_len=3, min_frequency=1)
    assert stats["truncated"] == 5
    assert stats["truncation_rate"] == 1.0
    # 截断后 eos 仍应在末尾
    enc = tokenizer.encode(db_path, stats["tokenizer_id"], "fire sword")
    assert len(enc["ids"]) == 3
    assert enc["tokens"][-1] == "<|eos|>"


def test_locked_set_forbids_edits_and_retrain(db_path, tmp_path, training_set):
    tokenizer.train_for_set(db_path, tmp_path / "tok", training_set,
                            vocab_size=256, max_seq_len=6, min_frequency=1)
    with pytest.raises(trainsets.LockedError):
        trainsets.rename_item(db_path, training_set, "cas:whatever", "x")
    with pytest.raises(trainsets.LockedError):
        trainsets.merge_image_sets(db_path, training_set, [1])
    with pytest.raises(trainsets.LockedError):
        trainsets.delete_set(db_path, training_set)
    with pytest.raises(ValueError):
        tokenizer.train_for_set(db_path, tmp_path / "tok", training_set,
                                vocab_size=256, max_seq_len=6, min_frequency=1)


def test_adopt_tokenizer(db_path, tmp_path, training_set):
    stats = tokenizer.train_for_set(db_path, tmp_path / "tok", training_set,
                                    vocab_size=256, max_seq_len=6, min_frequency=1)
    copied = trainsets.copy_set(db_path, training_set, "借用者")
    tokenizer.adopt_tokenizer(db_path, copied["id"], stats["tokenizer_id"])
    detail = trainsets.get_set(db_path, copied["id"])
    assert detail["locked"] is True
    assert detail["tokenizer"]["id"] == stats["tokenizer_id"]


def test_list_tokenizers(db_path, tmp_path, training_set):
    tokenizer.train_for_set(db_path, tmp_path / "tok", training_set,
                            vocab_size=256, max_seq_len=6, min_frequency=1)
    lst = tokenizer.list_tokenizers(db_path)
    assert len(lst) == 1
    assert lst[0]["training_set_name"] == "训练集"


FIXED = dict(output_size=16, patch_size=2, hidden_size=64, num_heads=4,
             mlp_ratio=2.0, dropout_prob=0.1, depth=2, text_depth=1)


def test_retrain_replaces_and_deletes_old(db_path, tmp_path, training_set):
    tok_dir = tmp_path / "tok"
    old = tokenizer.train_for_set(db_path, tok_dir, training_set,
                                  vocab_size=256, max_seq_len=6, min_frequency=1)
    new = tokenizer.retrain_for_set(db_path, tok_dir, training_set,
                                    vocab_size=256, max_seq_len=8, min_frequency=1)
    detail = trainsets.get_set(db_path, training_set)
    assert detail["tokenizer"]["id"] == new["tokenizer_id"]
    assert detail["tokenizer"]["max_seq_len"] == 8
    assert new["old_deleted"] is True
    assert not (tok_dir / f"{old['tokenizer_id']}.json").exists()
    with pytest.raises(tokenizer.TokenizerNotFoundError):
        tokenizer.get_tokenizer(db_path, old["tokenizer_id"])


def test_retrain_keeps_borrowed_old(db_path, tmp_path, training_set):
    tok_dir = tmp_path / "tok"
    old = tokenizer.train_for_set(db_path, tok_dir, training_set,
                                  vocab_size=256, max_seq_len=6, min_frequency=1)
    copied = trainsets.copy_set(db_path, training_set, "借用者")
    tokenizer.adopt_tokenizer(db_path, copied["id"], old["tokenizer_id"])
    new = tokenizer.retrain_for_set(db_path, tok_dir, training_set,
                                    vocab_size=256, max_seq_len=6, min_frequency=1)
    assert new["old_deleted"] is False
    assert (tok_dir / f"{old['tokenizer_id']}.json").exists()
    # 借用者仍绑定旧分词器,不受影响
    assert trainsets.get_set(db_path, copied["id"])["tokenizer"]["id"] == old["tokenizer_id"]


def test_retrain_blocked_with_models(db_path, images_dir, tmp_path, training_set):
    from server.core.training import models as msvc
    tokenizer.train_for_set(db_path, tmp_path / "tok", training_set,
                            vocab_size=256, max_seq_len=6, min_frequency=1)
    msvc.create_model(db_path, images_dir, training_set_id=training_set,
                      name="", fixed=dict(FIXED))
    with pytest.raises(ValueError, match="模型"):
        tokenizer.retrain_for_set(db_path, tmp_path / "tok", training_set,
                                  vocab_size=256, max_seq_len=6, min_frequency=1)


def test_retrain_requires_existing_tokenizer(db_path, tmp_path, training_set):
    with pytest.raises(ValueError, match="尚无分词器"):
        tokenizer.retrain_for_set(db_path, tmp_path / "tok", training_set,
                                  vocab_size=256, max_seq_len=6, min_frequency=1)
