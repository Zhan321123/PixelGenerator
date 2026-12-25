"""模型训练任务:Rectified Flow 训练循环,断点双权重 + 探针采样,指标落库。

- 断点同时存原始权重(续训)与 EMA 权重(出图);优化器状态随断点,按 design 规则重置
- 取消为协作式:循环检查 cancel_event,退出前落最终断点
- mean/std 归一化用固定参数里的值(创建/派生时已按训练集估算)
"""
import json
import math
from contextlib import contextmanager
from pathlib import Path

import numpy as np
import torch
from PIL import Image
from tokenizers import Tokenizer

from ...db import connect
from .. import settings as settings_svc
from ..model.dit import from_config
from ..model.flow import denorm_to_uint8, resolution_shift, rf_loss, sample_euler
from ..model.muon import Muon, split_for_muon
from . import models as model_svc
from .data import encode_names, load_training_data

PROBE_CFG = 4.0
PROBE_STEPS = 20
LOG_EVERY = 20  # 指标落库/进度推送间隔(步)
WEIGHT_DECAY = 0.01  # 仅作用 ≥2D 矩阵


def _build_optimizers(model: torch.nn.Module, temp: dict) -> list[torch.optim.Optimizer]:
    lr = temp["lr"]
    if temp["optimizer"] == "muon":
        muon_p, adamw_p = split_for_muon(model)
        # 伴随组(嵌入/头部/标量)lr 量级与 Muon 不同,缺省取较小安全值
        adamw_lr = temp.get("adamw_lr") or min(3e-4, lr)
        return [
            Muon(muon_p, lr=lr, weight_decay=WEIGHT_DECAY),
            torch.optim.AdamW(adamw_p, lr=adamw_lr, betas=(0.9, 0.95),
                              weight_decay=WEIGHT_DECAY),
        ]
    if temp["optimizer"] == "adamw":
        decay = [p for p in model.parameters() if p.ndim >= 2]
        nodecay = [p for p in model.parameters() if p.ndim < 2]
        return [torch.optim.AdamW(
            [{"params": decay, "weight_decay": WEIGHT_DECAY},
             {"params": nodecay, "weight_decay": 0.0}],
            lr=lr, betas=(0.9, 0.95))]
    raise ValueError(f"未知优化器: {temp['optimizer']}")


def _lr_factor(step: int, total: int, warmup: int) -> float:
    """warmup 线性 + cosine 衰减到 10%。"""
    if step < warmup:
        return (step + 1) / warmup
    p = min(1.0, (step - warmup) / max(1, total - warmup))
    return 0.1 + 0.45 * (1 + math.cos(math.pi * p))


def _ema_pairs(model, ema):
    """EMA/参数两列表严格同序(以模型 named_parameters 为准)。"""
    params = dict(model.named_parameters())
    keys = list(params)
    return [ema[k] for k in keys], [params[k] for k in keys]


def _ema_update(ema_list, param_list, decay: float) -> None:
    with torch.no_grad():
        torch._foreach_mul_(ema_list, decay)
        torch._foreach_add_(ema_list, param_list, alpha=1 - decay)


@contextmanager
def _ema_weights(model, ema: dict):
    """临时换入 EMA 权重做探针采样,用完还原(省一份模型驻留显存)。"""
    backup = {k: v.detach().clone() for k, v in model.named_parameters()}
    with torch.no_grad():
        for k, v in model.named_parameters():
            v.copy_(ema[k])
    try:
        yield
    finally:
        with torch.no_grad():
            for k, v in model.named_parameters():
                v.copy_(backup[k])


def _save_ckpt(db_path, checkpoints_dir, model_id, model, ema, optims, optimizer_name,
               step, epoch, training_set_id, fixed, loss_avg) -> Path:
    path = model_svc.ckpt_path_for(checkpoints_dir, model_id, step)
    path.parent.mkdir(parents=True, exist_ok=True)
    torch.save({
        "model": {k: v.detach().cpu() for k, v in model.state_dict().items()},
        "ema": {k: v.detach().cpu() for k, v in ema.items()},
        "optims": [o.state_dict() for o in optims],
        "optimizer": optimizer_name,
        "step": step, "epoch": epoch,
        "training_set_id": training_set_id,
        "fixed": fixed,
    }, path)
    with connect(db_path) as conn:
        conn.execute(
            "INSERT INTO checkpoints(model_id, step, path, metrics_json, created_at)"
            " VALUES (?,?,?,?,?)",
            (model_id, step, str(path), json.dumps({"loss": round(loss_avg, 6)}),
             model_svc._now()),
        )
    return path


def _probe_sample(db_path, model, ema, tokenizer_path, max_seq_len, fixed, step,
                  ckpt_path, device) -> None:
    """断点落盘时用 EMA 权重给设置里的探针词出样图:一词一张,拼 ceil(√n)² 正方形
    网格,末尾不足留空(透明);词表为空则不产样图。"""
    prompts = settings_svc.get(db_path)["train_prompts"]
    if not prompts:
        return
    ids = encode_names(tokenizer_path, max_seq_len, prompts)
    ids_t = torch.from_numpy(ids).to(device)
    grid_tokens = model.grid * model.grid
    shift = resolution_shift(grid_tokens)
    with _ema_weights(model, ema):
        with torch.autocast(device.type, torch.bfloat16, enabled=device.type == "cuda"):
            x1 = sample_euler(model, ids_t, fixed["output_size"], PROBE_STEPS,
                              PROBE_CFG, shift=shift, device=device)
    imgs = denorm_to_uint8(x1, fixed["mean"], fixed["std"])
    s = fixed["output_size"]
    side = math.ceil(math.sqrt(len(prompts)))
    grid = np.zeros((side * s, side * s, 4), dtype=np.uint8)  # 留空格透明
    for i, im in enumerate(imgs):
        r, c = divmod(i, side)
        grid[r * s:(r + 1) * s, c * s:(c + 1) * s] = im
    img = Image.fromarray(grid, "RGBA")
    scale = max(1, 64 // s)  # 小图放大便于肉眼检查
    if scale > 1:
        img = img.resize((grid.shape[1] * scale, grid.shape[0] * scale), Image.NEAREST)
    img.save(model_svc.sample_png_path(ckpt_path, step), "PNG")


def run(db_path: Path, images_dir: Path, checkpoints_dir: Path, model_id: int,
        temp: dict, update, cancel) -> dict:
    mrow = model_svc.get_model(db_path, model_id)
    fixed = mrow["fixed"]
    with connect(db_path) as conn:
        tok = conn.execute("SELECT * FROM tokenizers WHERE id=?",
                           (fixed["tokenizer_id"],)).fetchone()
    device = torch.device("cuda" if torch.cuda.is_available() else "cpu")

    model_svc.set_status(db_path, model_id, "training")
    model_svc.save_temp(db_path, model_id, temp)
    try:
        data = load_training_data(
            db_path, images_dir, mrow["training_set_id"], fixed["output_size"],
            tok["path"], tok["max_seq_len"], update=update)
        n = len(data["images"])
        if n == 0:
            raise ValueError(
                f"全部 {data['total']} 张被自动缩放规则跳过: {data['skipped']}")

        model = from_config(fixed).to(device)
        optims = _build_optimizers(model, temp)
        base_lrs = [[g["lr"] for g in o.param_groups] for o in optims]
        ema = {k: v.detach().clone() for k, v in model.named_parameters()}
        ema_list, param_list = _ema_pairs(model, ema)
        start_step = 0

        if temp.get("ckpt_id"):
            with connect(db_path) as conn:
                crow = conn.execute("SELECT * FROM checkpoints WHERE id=?",
                                    (temp["ckpt_id"],)).fetchone()
            if crow is None:
                raise ValueError(f"起点断点不存在: {temp['ckpt_id']}")
            ck = torch.load(crow["path"], map_location=device, weights_only=False)
            model_svc.assert_ckpt_compatible(fixed, ck["fixed"])
            model.load_state_dict(ck["model"])
            start_step = ck["step"]
            same_set = ck["training_set_id"] == mrow["training_set_id"]
            if same_set:  # 换训练集 → EMA 重置;同分布续训可延续
                ema = {k: v.to(device) for k, v in ck["ema"].items()}
                ema_list, param_list = _ema_pairs(model, ema)
            if same_set and ck["optimizer"] == temp["optimizer"]:
                # 换优化器或换训练集 → 优化器状态重置
                for o, sd in zip(optims, ck["optims"]):
                    o.load_state_dict(sd)

        steps_per_epoch = math.ceil(n / temp["batch_size"])
        total_rel = temp["num_epochs"] * steps_per_epoch
        warmup = max(10, min(2000, total_rel // 20))  # 5% 预热,夹 [10, 2000]
        images_t = torch.from_numpy(data["images"])  # CPU uint8,逐批搬运
        ids_t = torch.from_numpy(data["token_ids"])
        mean_t = torch.tensor(fixed["mean"], device=device).view(1, -1, 1, 1)
        std_t = torch.tensor(fixed["std"], device=device).view(1, -1, 1, 1)
        shift = resolution_shift(model.grid * model.grid)

        step = start_step
        epoch = 0
        run_loss, run_n = 0.0, 0
        loss_avg = 0.0
        update(0, total_rel, f"开始训练({n} 张,shift={shift:g})")
        for epoch in range(temp["num_epochs"]):
            perm = torch.randperm(n)
            for i in range(0, n, temp["batch_size"]):
                if cancel.is_set():
                    break
                idx = perm[i:i + temp["batch_size"]]
                x = images_t[idx].to(device, non_blocking=True).float()
                x = x.permute(0, 3, 1, 2).div_(255).sub_(mean_t).div_(std_t)
                ids = ids_t[idx].to(device, non_blocking=True)
                with torch.autocast(device.type, torch.bfloat16,
                                    enabled=device.type == "cuda"):
                    loss = rf_loss(model, x, ids, shift)
                loss.backward()
                torch.nn.utils.clip_grad_norm_(model.parameters(), 1.0)
                f = _lr_factor(step - start_step, total_rel, warmup)
                for o, bases in zip(optims, base_lrs):
                    for g, b in zip(o.param_groups, bases):
                        g["lr"] = b * f
                for o in optims:
                    o.step()
                for o in optims:
                    o.zero_grad(set_to_none=True)
                _ema_update(ema_list, param_list,
                            min(temp["ema_decay"], (1 + step) / (10 + step)))
                run_loss += loss.item()
                run_n += 1
                step += 1
                s = step - start_step
                if s % LOG_EVERY == 0:
                    loss_avg = run_loss / run_n
                    run_loss, run_n = 0.0, 0
                    with connect(db_path) as conn:
                        conn.execute(
                            "INSERT OR REPLACE INTO train_metrics(model_id, step, loss, lr, ts)"
                            " VALUES (?,?,?,?,?)",
                            (model_id, step, round(loss_avg, 6),
                             round(temp["lr"] * f, 8), model_svc._now()))
                    update(s, total_rel, f"step {step} loss {loss_avg:.4f}")
                if s % temp["save_every"] == 0:
                    path = _save_ckpt(db_path, checkpoints_dir, model_id, model, ema,
                                      optims, temp["optimizer"], step, epoch,
                                      mrow["training_set_id"], fixed,
                                      loss_avg or loss.item())
                    update(s, total_rel, f"断点 step {step},探针采样中")
                    _probe_sample(db_path, model, ema, tok["path"],
                                  tok["max_seq_len"], fixed, step, path, device)
            if cancel.is_set():
                break

        # 收尾:无论完成/取消都落最终断点,便于从中止点续训
        if step > start_step and (step - start_step) % temp["save_every"] != 0:
            path = _save_ckpt(db_path, checkpoints_dir, model_id, model, ema, optims,
                              temp["optimizer"], step, epoch,
                              mrow["training_set_id"], fixed, loss_avg or loss.item())
            _probe_sample(db_path, model, ema, tok["path"], tok["max_seq_len"],
                          fixed, step, path, device)
        return {"steps": step - start_step, "kept": n, "skipped": data["skipped"],
                "canceled": cancel.is_set()}
    except torch.cuda.OutOfMemoryError as e:
        raise RuntimeError("显存不足:调小 batchSize,或降低 hiddenSize/depth/outputSize") from e
    finally:
        model_svc.set_status(db_path, model_id, "idle")
