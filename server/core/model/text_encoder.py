"""小型双向文本编码器:与 DiT 联合训练,输出 token 级序列(供单流拼接)。

现代件与主塔一致:pre-RMSNorm + RoPE-1D + SwiGLU;短英文短语场景,2 层起步。
"""
import torch
import torch.nn as nn

from .layers import JointAttention, RoPE, SwiGLU


class TextBlock(nn.Module):
    """无 adaLN 的 plain pre-norm block。"""

    def __init__(self, dim: int, num_heads: int, mlp_ratio: float):
        super().__init__()
        self.norm1 = nn.RMSNorm(dim, elementwise_affine=False, eps=1e-6)
        self.attn = JointAttention(dim, num_heads)
        self.norm2 = nn.RMSNorm(dim, elementwise_affine=False, eps=1e-6)
        self.mlp = SwiGLU(dim, mlp_ratio)

    def forward(self, x, cos, sin, key_padding_mask):
        x = x + self.attn(self.norm1(x), cos, sin, key_padding_mask)
        x = x + self.mlp(self.norm2(x))
        return x


class TextEncoder(nn.Module):
    def __init__(self, vocab_size: int, max_len: int, dim: int, depth: int = 2,
                 num_heads: int = 4, mlp_ratio: float = 4.0, pad_token_id: int = 0):
        super().__init__()
        self.pad_token_id = pad_token_id
        self.tok_emb = nn.Embedding(vocab_size, dim)
        self.rope = RoPE(dim // num_heads, max_text_len=max_len, max_grid=1)
        self.blocks = nn.ModuleList(
            TextBlock(dim, num_heads, mlp_ratio) for _ in range(depth)
        )
        self.norm_out = nn.RMSNorm(dim, eps=1e-6)

    def pad_mask(self, token_ids: torch.Tensor) -> torch.Tensor:
        """True=pad;全 pad 行(CFG 无条件路)放开掩码防 softmax NaN。"""
        kpm = token_ids == self.pad_token_id
        all_pad = kpm.all(dim=1)
        if all_pad.any():
            kpm = kpm.clone()
            kpm[all_pad] = False
        return kpm

    def forward(self, token_ids: torch.Tensor) -> torch.Tensor:
        """(B, T) → (B, T, D) token 级特征。"""
        kpm = self.pad_mask(token_ids)
        cos, sin = self.rope.cos_sin(token_ids.shape[1], grid=0)
        x = self.tok_emb(token_ids)
        for block in self.blocks:
            x = block(x, cos, sin, kpm)
        return self.norm_out(x)
