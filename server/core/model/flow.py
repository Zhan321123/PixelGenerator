"""Rectified Flow:训练目标(v 预测 + logit-normal t 采样)与 Euler 采样器。

约定 t=1 纯噪声、t=0 数据:x_t = t*eps + (1-t)*x1,目标 v = eps - x1。
shift 按图像 token 数缩放(SD3):分辨率越高冗余越多,噪声强度需向高 t 端偏移。
"""
import math

import numpy as np
import torch
import torch.nn.functional as F

LOGIT_MEAN = 0.0
LOGIT_STD = 1.0
BASE_TOKENS = 64  # 16×16/patch2 的图像 token 数,作为 shift=1 的基准


def resolution_shift(num_img_tokens: int) -> float:
    return math.sqrt(num_img_tokens / BASE_TOKENS)


def sample_t(batch: int, device, shift: float = 1.0) -> torch.Tensor:
    u = torch.randn(batch, device=device) * LOGIT_STD + LOGIT_MEAN
    t = torch.sigmoid(u)
    return shift * t / (1 + (shift - 1) * t)


def rf_loss(model, x1: torch.Tensor, token_ids: torch.Tensor,
            shift: float = 1.0) -> torch.Tensor:
    eps = torch.randn_like(x1)
    t = sample_t(x1.shape[0], x1.device, shift)
    tw = t.view(-1, 1, 1, 1)
    xt = tw * eps + (1 - tw) * x1
    pred = model(xt, t, token_ids)
    return F.mse_loss(pred.float(), (eps - x1).float())


def denorm_to_uint8(x1: torch.Tensor, mean: list, std: list) -> np.ndarray:
    """归一化空间 → [0,255] uint8 NHWC(design:结果截断 0-255)。"""
    mean_t = torch.tensor(mean, device=x1.device).view(1, -1, 1, 1)
    std_t = torch.tensor(std, device=x1.device).view(1, -1, 1, 1)
    x = (x1.float() * std_t + mean_t).clamp(0, 1)
    return (x * 255).round().byte().permute(0, 2, 3, 1).cpu().numpy()


@torch.no_grad()
def sample_euler(model, token_ids: torch.Tensor, img_size: int, steps: int,
                 cfg_scale: float, shift: float = 1.0, device: str = "cuda",
                 channels: int = 4) -> torch.Tensor:
    """从纯噪声 Euler 积分到 t=0,返回归一化空间的 x1(调用方负责反归一化)。"""
    was_training = model.training
    model.eval()
    b = token_ids.shape[0]
    x = torch.randn(b, channels, img_size, img_size, device=device)
    ts = torch.linspace(1.0, 0.0, steps + 1, device=device)
    for i in range(steps):
        t = torch.full((b,), ts[i].item(), device=device)
        v = model.forward_with_cfg(x, t, token_ids, cfg_scale)
        x = x + (ts[i + 1] - ts[i]).item() * v
    if was_training:
        model.train()
    return x
