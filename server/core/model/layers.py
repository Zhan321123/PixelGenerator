"""现代 DiT 基础件:RoPE / QK-Norm 注意力 / SwiGLU / adaLN 调制 / 时间步嵌入。"""
import math

import torch
import torch.nn as nn
import torch.nn.functional as F


def modulate(x: torch.Tensor, shift: torch.Tensor, scale: torch.Tensor) -> torch.Tensor:
    return x * (1 + scale.unsqueeze(1)) + shift.unsqueeze(1)


class RoPE(nn.Module):
    """轴分解 2D RoPE(图像)+ 1D RoPE(文本前缀),按 token 位置拼 cos/sin。

    head_dim 须被 4 整除:旋转维一半给文本整段,图像侧再均分 H/W 两轴。
    零位置参数,换分辨率只需改 grid,天然支持 img_size 配置化。
    """

    def __init__(self, head_dim: int, max_text_len: int, max_grid: int, base: float = 10000.0):
        super().__init__()
        if head_dim % 4 != 0:
            raise ValueError(f"head_dim={head_dim} 须被 4 整除(RoPE 2D 轴分解)")
        half, quarter = head_dim // 2, head_dim // 4
        text_freqs = torch.outer(
            torch.arange(max_text_len, dtype=torch.float32),
            base ** (-torch.arange(0, half, dtype=torch.float32) / half),
        )  # (T, half)
        axis_freqs = torch.outer(
            torch.arange(max_grid, dtype=torch.float32),
            base ** (-torch.arange(0, quarter, dtype=torch.float32) / quarter),
        )  # (G, quarter)
        # persistent=False:频率可重算,不进 state_dict(EMA/ckpt 不含)
        self.register_buffer("text_cos", text_freqs.cos(), persistent=False)
        self.register_buffer("text_sin", text_freqs.sin(), persistent=False)
        self.register_buffer("axis_cos", axis_freqs.cos(), persistent=False)
        self.register_buffer("axis_sin", axis_freqs.sin(), persistent=False)

    def cos_sin(self, text_len: int, grid: int) -> tuple[torch.Tensor, torch.Tensor]:
        """返回 (text_len + grid*grid, head_dim//2);grid=0 时仅文本段。"""
        img_cos = torch.cat([
            self.axis_cos[:grid].repeat_interleave(grid, dim=0),  # 行号 h
            self.axis_cos[:grid].repeat(grid, 1),                 # 列号 w
        ], dim=-1)
        img_sin = torch.cat([
            self.axis_sin[:grid].repeat_interleave(grid, dim=0),
            self.axis_sin[:grid].repeat(grid, 1),
        ], dim=-1)
        cos = torch.cat([self.text_cos[:text_len], img_cos], dim=0)
        sin = torch.cat([self.text_sin[:text_len], img_sin], dim=0)
        return cos, sin


def apply_rope(x: torch.Tensor, cos: torch.Tensor, sin: torch.Tensor) -> torch.Tensor:
    """x: (B, H, S, D);cos/sin: (S, D//2)。rotate-half 约定。"""
    half = x.shape[-1] // 2
    x1, x2 = x[..., :half], x[..., half:]
    c = cos.view(1, 1, cos.shape[0], half).to(x.dtype)
    s = sin.view(1, 1, sin.shape[0], half).to(x.dtype)
    return torch.cat([x1 * c - x2 * s, x2 * c + x1 * s], dim=-1)


class JointAttention(nn.Module):
    """QK-Norm + SDPA 自注意力;key_padding_mask 只盖文本前缀的 pad 位。"""

    def __init__(self, dim: int, num_heads: int):
        super().__init__()
        if dim % num_heads != 0:
            raise ValueError(f"hidden_size={dim} 须被 num_heads={num_heads} 整除")
        self.num_heads = num_heads
        self.head_dim = dim // num_heads
        self.qkv = nn.Linear(dim, dim * 3, bias=False)
        self.q_norm = nn.RMSNorm(self.head_dim, eps=1e-6)
        self.k_norm = nn.RMSNorm(self.head_dim, eps=1e-6)
        self.proj = nn.Linear(dim, dim, bias=False)

    def forward(self, x: torch.Tensor, cos: torch.Tensor, sin: torch.Tensor,
                key_padding_mask: torch.Tensor | None = None) -> torch.Tensor:
        b, s, d = x.shape
        q, k, v = (
            self.qkv(x)
            .reshape(b, s, 3, self.num_heads, self.head_dim)
            .permute(2, 0, 3, 1, 4)
            .unbind(0)
        )  # 各 (B, H, S, head_dim)
        q = apply_rope(self.q_norm(q), cos, sin)
        k = apply_rope(self.k_norm(k), cos, sin)
        attn_mask = None
        if key_padding_mask is not None:  # True=pad,SDPA 布尔掩码 True=参与
            attn_mask = (~key_padding_mask).view(b, 1, 1, s)
        out = F.scaled_dot_product_attention(q, k, v, attn_mask=attn_mask)
        return self.proj(out.transpose(1, 2).reshape(b, s, d))


class SwiGLU(nn.Module):
    """门控 MLP;隐藏维按 2/3 折算,与 GELU-4x 保持参数量对齐。"""

    def __init__(self, dim: int, mlp_ratio: float):
        super().__init__()
        inner = max(8, round(dim * mlp_ratio * 2 / 3 / 8) * 8)
        self.w12 = nn.Linear(dim, inner * 2, bias=False)
        self.w3 = nn.Linear(inner, dim, bias=False)

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        a, b = self.w12(x).chunk(2, dim=-1)
        return self.w3(F.silu(a) * b)


class TimestepEmbedder(nn.Module):
    """连续 t(预先放大到 [0,1000])→ sinusoidal → MLP。"""

    def __init__(self, hidden_size: int, frequency_embedding_size: int = 128):
        super().__init__()
        self.mlp = nn.Sequential(
            nn.Linear(frequency_embedding_size, hidden_size, bias=True),
            nn.SiLU(),
            nn.Linear(hidden_size, hidden_size, bias=True),
        )
        self.frequency_embedding_size = frequency_embedding_size

    @staticmethod
    def timestep_embedding(t: torch.Tensor, dim: int, max_period: int = 10000) -> torch.Tensor:
        half = dim // 2
        freqs = torch.exp(
            -math.log(max_period) * torch.arange(half, dtype=torch.float32) / half
        ).to(device=t.device)
        args = t[:, None].float() * freqs[None]
        return torch.cat([torch.cos(args), torch.sin(args)], dim=-1)

    def forward(self, t: torch.Tensor) -> torch.Tensor:
        return self.mlp(self.timestep_embedding(t, self.frequency_embedding_size))
