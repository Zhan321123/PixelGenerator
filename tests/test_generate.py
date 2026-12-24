"""生成端到端(CPU 小配置):EMA 采样出图、历史、真删除、清空。"""
import threading
from pathlib import Path

import pytest

from server.config import ALL_SET_NAME
from server.core.dataset import sets as img_sets
from server.core.generate import service
from server.core.training import models as svc
from server.core.training import tokenizer, trainsets, trainer
from tests.conftest import make_png, rgba_image


@pytest.fixture()
def env(db_path, images_dir, tmp_path):
    """训一个 10 步的小模型,拿到真实断点。"""
    sid = img_sets.create_set(db_path, "图源")["id"]
    files = [(f"item{i}.png", make_png(rgba_image((i * 30, 5, 200, 255), size=16)))
             for i in range(8)]
    img_sets.import_batch(db_path, images_dir, ALL_SET_NAME, sid, files)
    ts = trainsets.create_set(db_path, "训练集", [sid])
    tokenizer.train_for_set(db_path, tmp_path / "tok", ts["id"],
                            vocab_size=256, max_seq_len=6, min_frequency=1)
    m = svc.create_model(db_path, images_dir, training_set_id=ts["id"], name="m",
                         fixed=dict(output_size=16, patch_size=2, hidden_size=64,
                                    num_heads=4, mlp_ratio=2.0, dropout_prob=0.1,
                                    depth=1, text_depth=1))
    trainer.run(db_path, images_dir, tmp_path / "ckpts", m["id"],
                dict(num_epochs=5, batch_size=4, num_workers=0, lr=1e-3,
                     optimizer="adamw", ema_decay=0.99, save_every=10,
                     ckpt_id=None, adamw_lr=None),
                lambda *a: None, threading.Event())
    ckpt_id = svc.list_checkpoints(db_path, tmp_path / "ckpts", m["id"])[-1]["id"]
    return {"db": db_path, "outputs": tmp_path / "outputs", "ckpt_id": ckpt_id}


def test_generate_and_delete(env):
    r = service.run(env["db"], env["outputs"], checkpoint_id=env["ckpt_id"],
                    prompts=["fire sword", "", "ice shield"],  # 空提示词被过滤
                    count_per_prompt=2, cfg_scale=3.0, steps=4,
                    update=lambda *a: None, cancel=threading.Event())
    assert r["generated"] == 4  # 2 有效词 × 2
    hist = service.list_history(env["db"])
    assert len(hist) == 4
    assert hist[0]["model_name"] == "m" and hist[0]["cfg_scale"] == 3.0
    assert len({h["batch"] for h in hist}) == 1  # 同一批
    for h in hist:
        assert Path(h["path"]).exists()

    # 真删除:行与文件一起消失,批目录空了连带移除
    for h in hist:
        service.delete_generation(env["db"], h["id"])
    assert service.list_history(env["db"]) == []
    assert not any(env["outputs"].iterdir())


def test_clear_generations(env):
    service.run(env["db"], env["outputs"], checkpoint_id=env["ckpt_id"],
                prompts=["a", "b"], count_per_prompt=2, cfg_scale=2.0, steps=2,
                update=lambda *a: None, cancel=threading.Event())
    service.run(env["db"], env["outputs"], checkpoint_id=env["ckpt_id"],
                prompts=["c"], count_per_prompt=1, cfg_scale=2.0, steps=2,
                update=lambda *a: None, cancel=threading.Event())
    n = service.clear_generations(env["db"], env["outputs"])
    assert n == 5
    assert service.list_history(env["db"]) == []
    assert list(env["outputs"].iterdir()) == []
