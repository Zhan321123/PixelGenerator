"""Muon 优化器:隐藏层 2D 矩阵专用(动量 + Newton-Schulz 正交化)。

嵌入/Norm/输出头等非矩阵参数仍交 AdamW(split_for_muon 分组)。
小模型(~0.1B)步效率约 1.4× AdamW;lr 量级与 AdamW 不同,建议 0.01~0.05。
"""
import torch
from torch import Tensor


@torch.no_grad()
def _zeropower_ns5(G: Tensor, steps: int = 5) -> Tensor:
    """Newton-Schulz 五次迭代近似正交化(G 的半正交投影)。"""
    assert G.ndim == 2
    a, b, c = 3.4445, -4.7750, 2.0315
    X = G.bfloat16() if G.is_cuda else G.float()
    transposed = X.size(0) > X.size(1)
    if transposed:
        X = X.mT
    X = X / (X.norm() + 1e-7)
    for _ in range(steps):
        A = X @ X.mT
        B = b * A + c * (A @ A)
        X = a * X + B @ X
    if transposed:
        X = X.mT
    return X.to(G.dtype)


class Muon(torch.optim.Optimizer):
    def __init__(self, params, lr: float = 0.02, momentum: float = 0.95,
                 nesterov: bool = True, ns_steps: int = 5, weight_decay: float = 0.0):
        defaults = dict(lr=lr, momentum=momentum, nesterov=nesterov,
                        ns_steps=ns_steps, weight_decay=weight_decay)
        super().__init__(params, defaults)

    @torch.no_grad()
    def step(self, closure=None):
        for group in self.param_groups:
            lr, mom = group["lr"], group["momentum"]
            for p in group["params"]:
                if p.grad is None:
                    continue
                g = p.grad
                state = self.state[p]
                if "momentum_buffer" not in state:
                    state["momentum_buffer"] = torch.zeros_like(g)
                buf = state["momentum_buffer"]
                buf.mul_(mom).add_(g)
                d = g.add(buf, alpha=mom) if group["nesterov"] else buf
                d = _zeropower_ns5(d, group["ns_steps"])
                if group["weight_decay"]:
                    p.mul_(1 - lr * group["weight_decay"])
                scale = max(1.0, p.size(-2) / p.size(-1)) ** 0.5
                p.add_(d, alpha=-lr * scale)


def split_for_muon(model: torch.nn.Module) -> tuple[list[Tensor], list[Tensor]]:
    """隐藏层 2D 矩阵 → Muon;嵌入/输出头/Norm/偏置/卷积 → AdamW。"""
    muon, adamw = [], []
    for name, p in model.named_parameters():
        if p.ndim == 2 and "tok_emb" not in name and "proj_f" not in name:
            muon.append(p)
        else:
            adamw.append(p)
    return muon, adamw
