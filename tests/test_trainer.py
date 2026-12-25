"""训练端到端(CPU 小配置):指标落库、双权重断点、探针样图、续训步号、取消、Muon。"""
import threading

import pytest
import torch
from PIL import Image

from server.config import ALL_SET_NAME
from server.core import settings as settings_svc
from server.core.dataset import sets as img_sets
from server.core.training import models as svc
from server.core.training import tokenizer, trainsets, trainer
from tests.conftest import make_png, rgba_image

FIXED = dict(output_size=16, patch_size=2, hidden_size=64, num_heads=4,
             mlp_ratio=2.0, dropout_prob=0.1, depth=1, text_depth=1)


@pytest.fixture()
def env(db_path, images_dir, tmp_path):
    """8 图训练集 + 分词器 + 小模型;返回常用路径与 model_id。"""
    sid = img_sets.create_set(db_path, "图源")["id"]
    files = [(f"item{i}.png", make_png(rgba_image((i * 30, 5, 200, 255), size=16)))
             for i in range(8)]
    img_sets.import_batch(db_path, images_dir, ALL_SET_NAME, sid, files)
    ts = trainsets.create_set(db_path, "训练集", [sid])
    tokenizer.train_for_set(db_path, tmp_path / "tok", ts["id"],
                            vocab_size=256, max_seq_len=6, min_frequency=1)
    m = svc.create_model(db_path, images_dir, training_set_id=ts["id"],
                         name="", fixed=dict(FIXED))
    return {"db": db_path, "images": images_dir, "ckpts": tmp_path / "ckpts",
            "set_id": ts["id"], "model_id": m["id"]}


def _temp(**over) -> dict:
    t = dict(num_epochs=10, batch_size=4, num_workers=0, lr=1e-3,
             optimizer="adamw", ema_decay=0.99, save_every=5, ckpt_id=None,
             adamw_lr=None)
    return {**t, **over}


def test_train_completes(env):
    # 8 张 / batch 4 → 2 步/epoch;10 epochs = 20 步;save_every=5 → 4 个断点
    r = trainer.run(env["db"], env["images"], env["ckpts"], env["model_id"],
                    _temp(), lambda *a: None, threading.Event())
    assert r["steps"] == 20 and r["kept"] == 8 and not r["canceled"]
    ckpts = svc.list_checkpoints(env["db"], env["ckpts"], env["model_id"])
    assert [c["step"] for c in ckpts] == [5, 10, 15, 20]
    assert all(c["has_sample"] for c in ckpts)  # 探针样图齐备
    metrics = svc.list_metrics(env["db"], env["model_id"])
    assert len(metrics) == 1 and metrics[0]["step"] == 20  # LOG_EVERY=20
    assert metrics[0]["loss"] > 0
    assert svc.get_model(env["db"], env["model_id"])["status"] == "idle"
    # 断点双权重:原始 + EMA + 优化器状态
    ck = torch.load(ckpts[-1]["path"], map_location="cpu", weights_only=False)
    assert {"model", "ema", "optims", "step", "fixed"} <= set(ck)


def test_resume_continues_step(env):
    trainer.run(env["db"], env["images"], env["ckpts"], env["model_id"],
                _temp(num_epochs=5), lambda *a: None, threading.Event())  # → step 10
    ckpt_id = svc.list_checkpoints(env["db"], env["ckpts"], env["model_id"])[-1]["id"]
    r = trainer.run(env["db"], env["images"], env["ckpts"], env["model_id"],
                    _temp(num_epochs=5, ckpt_id=ckpt_id), lambda *a: None,
                    threading.Event())
    assert r["steps"] == 10
    ckpts = svc.list_checkpoints(env["db"], env["ckpts"], env["model_id"])
    assert ckpts[-1]["step"] == 20  # 步号延续


def test_cancel_saves_final_ckpt(env):
    cancel = threading.Event()
    updates = []

    def update(p, t, msg):
        updates.append(p)
        if p > 0:  # 训练推进后立即请求取消
            cancel.set()

    r = trainer.run(env["db"], env["images"], env["ckpts"], env["model_id"],
                    _temp(num_epochs=100), update, cancel)
    assert r["canceled"] is True and r["steps"] > 0
    assert svc.list_checkpoints(env["db"], env["ckpts"], env["model_id"])  # 收尾断点已落
    assert svc.get_model(env["db"], env["model_id"])["status"] == "idle"


def test_muon_optimizer_runs(env):
    r = trainer.run(env["db"], env["images"], env["ckpts"], env["model_id"],
                    _temp(num_epochs=2, optimizer="muon", lr=0.02),
                    lambda *a: None, threading.Event())
    assert r["steps"] == 4


def test_probe_grid_follows_settings(env):
    # 2 个探针词 → 2×2 网格(s=16,放大×4 → cell 64px),末尾两格留空透明
    settings_svc.update(env["db"], ["sword", "shield"], [], "grid8")
    trainer.run(env["db"], env["images"], env["ckpts"], env["model_id"],
                _temp(num_epochs=5), lambda *a: None, threading.Event())
    ckpts = svc.list_checkpoints(env["db"], env["ckpts"], env["model_id"])
    assert all(c["has_sample"] for c in ckpts)
    img = Image.open(svc.sample_png_path(ckpts[-1]["path"], ckpts[-1]["step"]))
    assert img.size == (128, 128)
    assert img.getpixel((96, 96))[3] == 0  # 末尾留空格(cell 1,1)透明


def test_probe_prompts_empty_skips_sample(env):
    settings_svc.update(env["db"], [], [], "grid8")
    trainer.run(env["db"], env["images"], env["ckpts"], env["model_id"],
                _temp(num_epochs=5), lambda *a: None, threading.Event())
    ckpts = svc.list_checkpoints(env["db"], env["ckpts"], env["model_id"])
    assert ckpts and not any(c["has_sample"] for c in ckpts)


def test_autoscale_skip_counting(db_path, images_dir, tmp_path, env):
    # outputSize=32:16² 图最近邻放大 ×2;混入 24²(不整除)与 48²(超大)应被跳过计数
    sid = img_sets.create_set(db_path, "异尺寸")["id"]
    files = [("a.png", make_png(rgba_image((9, 9, 9, 255), size=16))),
             ("b.png", make_png(rgba_image((8, 8, 8, 255), size=24))),
             ("c.png", make_png(rgba_image((7, 7, 7, 255), size=48)))]
    img_sets.import_batch(db_path, images_dir, ALL_SET_NAME, sid, files)
    ts = trainsets.create_set(db_path, "异尺寸集", [sid])
    tokenizer.train_for_set(db_path, tmp_path / "tok3", ts["id"],
                            vocab_size=256, max_seq_len=6, min_frequency=1)
    m = svc.create_model(db_path, images_dir, training_set_id=ts["id"], name="",
                         fixed=dict(FIXED, output_size=32))
    r = trainer.run(db_path, images_dir, tmp_path / "ckpts3", m["id"],
                    _temp(num_epochs=1), lambda *a: None, threading.Event())
    assert r["kept"] == 1
    assert r["skipped"] == {"incompatible": 1, "oversize": 1}
