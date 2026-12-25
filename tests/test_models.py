"""模型档案服务:创建校验、派生(微调分叉)、断点兼容、删除。"""
import json

import pytest

from server.config import ALL_SET_NAME
from server.core.dataset import sets as img_sets
from server.core.training import models as svc
from server.core.training import tokenizer, trainsets
from server.db import connect
from tests.conftest import make_png, rgba_image

FIXED = dict(output_size=16, patch_size=2, hidden_size=64, num_heads=4,
             mlp_ratio=2.0, dropout_prob=0.1, depth=2, text_depth=1)


@pytest.fixture()
def locked_set(db_path, images_dir, tmp_path) -> dict:
    """8 图训练集 + 分词器(已锁定)。"""
    sid = img_sets.create_set(db_path, "图源")["id"]
    files = [(f"item{i}.png", make_png(rgba_image((i * 30, 10, 20, 255), size=16)))
             for i in range(8)]
    img_sets.import_batch(db_path, images_dir, ALL_SET_NAME, sid, files)
    ts = trainsets.create_set(db_path, "训练集", [sid])
    stats = tokenizer.train_for_set(db_path, tmp_path / "tok", ts["id"],
                                    vocab_size=256, max_seq_len=6, min_frequency=1)
    return {"set_id": ts["id"], "tokenizer_id": stats["tokenizer_id"]}


def _fake_ckpt(db_path, tmp_path, model_id: int, step: int = 100) -> int:
    """直接插断点行(文件内容不在本组测试范围)。"""
    p = tmp_path / "ckpts" / str(model_id) / f"ckpt-step-{step:07d}.pt"
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_bytes(b"fake")
    with connect(db_path) as conn:
        cur = conn.execute(
            "INSERT INTO checkpoints(model_id, step, path, metrics_json, created_at)"
            " VALUES (?,?,?,?,?)",
            (model_id, step, str(p), json.dumps({"loss": 1.5}), "2026-01-01T00:00:00+00:00"))
        return cur.lastrowid


def test_create_model(db_path, images_dir, locked_set):
    m = svc.create_model(db_path, images_dir, training_set_id=locked_set["set_id"],
                         name="", fixed=dict(FIXED))
    assert m["name"] == f"模型 {m['id']}"
    assert m["status"] == "configuring"
    f = m["fixed"]
    assert f["vocab_size"] > 0 and f["pad_token_id"] == 3
    assert len(f["mean"]) == 4 and len(f["std"]) == 4
    assert 0 <= f["mean"][0] <= 1
    assert f["params_count"] > 0


def test_create_requires_tokenizer(db_path, images_dir, locked_set):
    copied = trainsets.copy_set(db_path, locked_set["set_id"], "未锁定副本")
    with pytest.raises(ValueError, match="分词器"):
        svc.create_model(db_path, images_dir, training_set_id=copied["id"],
                         name="", fixed=dict(FIXED))


def test_fixed_validation(db_path, images_dir, locked_set):
    bad = dict(FIXED, hidden_size=60, num_heads=4)  # head_dim=15 不被 4 整除
    with pytest.raises(ValueError, match="4 整除"):
        svc.create_model(db_path, images_dir, training_set_id=locked_set["set_id"],
                         name="", fixed=bad)


def test_derive_copies_fixed_and_suggests_lr(db_path, images_dir, tmp_path, locked_set):
    parent = svc.create_model(db_path, images_dir, training_set_id=locked_set["set_id"],
                              name="基础", fixed=dict(FIXED))
    svc.save_temp(db_path, parent["id"], {"lr": 2e-4})
    ckpt_id = _fake_ckpt(db_path, tmp_path, parent["id"])
    child = svc.derive_model(db_path, images_dir, model_id=parent["id"],
                             checkpoint_id=ckpt_id,
                             target_training_set_id=locked_set["set_id"], name="")
    assert child["parent_model_id"] == parent["id"]
    assert child["fixed"]["hidden_size"] == FIXED["hidden_size"]
    assert child["temp"]["lr"] == pytest.approx(2e-5)  # 微调默认 1/10
    assert child["temp"]["ckpt_id"] == ckpt_id


def test_derive_tokenizer_mismatch(db_path, images_dir, tmp_path, locked_set):
    parent = svc.create_model(db_path, images_dir, training_set_id=locked_set["set_id"],
                              name="", fixed=dict(FIXED))
    ckpt_id = _fake_ckpt(db_path, tmp_path, parent["id"])
    # 另一训练集训练了自己的分词器 → 词表不同,拒绝派生
    sid2 = img_sets.create_set(db_path, "图源2")["id"]
    img_sets.import_batch(db_path, images_dir, ALL_SET_NAME, sid2,
                          [("other.png", make_png(rgba_image((1, 2, 3, 255), size=16)))])
    ts2 = trainsets.create_set(db_path, "另一集", [sid2])
    tokenizer.train_for_set(db_path, tmp_path / "tok2", ts2["id"],
                            vocab_size=256, max_seq_len=6, min_frequency=1)
    with pytest.raises(ValueError, match="同一分词器"):
        svc.derive_model(db_path, images_dir, model_id=parent["id"],
                         checkpoint_id=ckpt_id, target_training_set_id=ts2["id"], name="")


def test_compatible_checkpoints(db_path, images_dir, tmp_path, locked_set):
    a = svc.create_model(db_path, images_dir, training_set_id=locked_set["set_id"],
                         name="A", fixed=dict(FIXED))
    b = svc.create_model(db_path, images_dir, training_set_id=locked_set["set_id"],
                         name="B", fixed=dict(FIXED))  # 同结构
    c = svc.create_model(db_path, images_dir, training_set_id=locked_set["set_id"],
                         name="C", fixed=dict(FIXED, depth=4))  # 不同结构
    _fake_ckpt(db_path, tmp_path, a["id"], 100)
    _fake_ckpt(db_path, tmp_path, b["id"], 200)
    _fake_ckpt(db_path, tmp_path, c["id"], 300)
    compat = svc.compatible_checkpoints(db_path, a["id"])
    steps = sorted(x["step"] for x in compat)
    assert steps == [100, 200]  # C 的 300 不兼容
    own = [x for x in compat if x["own"]]
    assert len(own) == 1 and own[0]["loss"] == 1.5


def test_delete_model_removes_files(db_path, images_dir, tmp_path, locked_set):
    m = svc.create_model(db_path, images_dir, training_set_id=locked_set["set_id"],
                         name="", fixed=dict(FIXED))
    _fake_ckpt(db_path, tmp_path, m["id"])
    ckpts_dir = tmp_path / "ckpts"
    assert (ckpts_dir / str(m["id"])).exists()
    svc.delete_model(db_path, ckpts_dir, m["id"])
    assert not (ckpts_dir / str(m["id"])).exists()
    with pytest.raises(svc.ModelNotFoundError):
        svc.get_model(db_path, m["id"])


def test_storage_bytes(db_path, images_dir, tmp_path, locked_set):
    m = svc.create_model(db_path, images_dir, training_set_id=locked_set["set_id"],
                         name="", fixed=dict(FIXED))
    assert svc.storage_bytes(tmp_path / "ckpts", m["id"]) == 0
    _fake_ckpt(db_path, tmp_path, m["id"])
    assert svc.storage_bytes(tmp_path / "ckpts", m["id"]) == 4  # b"fake"


def test_delete_checkpoint_cascades_generations(db_path, images_dir, tmp_path, locked_set):
    m = svc.create_model(db_path, images_dir, training_set_id=locked_set["set_id"],
                         name="", fixed=dict(FIXED))
    ckpt_id = _fake_ckpt(db_path, tmp_path, m["id"])
    gen_dir = tmp_path / "outputs" / "gen_test"
    gen_dir.mkdir(parents=True)
    gen_file = gen_dir / "000_x.png"
    gen_file.write_bytes(b"png")
    with connect(db_path) as conn:
        conn.execute(
            "INSERT INTO generations(checkpoint_id, prompt, params_json, path, batch, created_at)"
            " VALUES (?,?,?,?,?,?)",
            (ckpt_id, "p", "{}", str(gen_file), "gen_test", "2026-01-01T00:00:00+00:00"))
    svc.delete_checkpoint(db_path, tmp_path / "ckpts", m["id"], ckpt_id)
    assert not gen_file.exists()  # 生成图真删除
    assert not gen_dir.exists()   # 空批目录一并移除
    with connect(db_path) as conn:
        assert conn.execute("SELECT COUNT(*) AS c FROM generations").fetchone()["c"] == 0
        assert conn.execute("SELECT COUNT(*) AS c FROM checkpoints").fetchone()["c"] == 0
    with pytest.raises(svc.CheckpointNotFoundError):
        svc.delete_checkpoint(db_path, tmp_path / "ckpts", m["id"], ckpt_id)
