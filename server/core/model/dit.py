"""PixelDiT:像素空间文生图 DiT(单流拼接条件注入 + adaLN-Zero 注入 t)。

序列布局:[文本 T | 图像 G*G],同一自注意力流;adaLN 调制整条流(文本侧随流自适应,
zero-init 门控保证开局恒等)。CFG:可学 null_text 替换整条文本前缀。
尺寸相关仅 patch_embed / unpatchify 两处,RoPE 无位置参数。
"""
import torch
import torch.nn as nn

from .layers import JointAttention, RoPE, SwiGLU, TimestepEmbedder, modulate
from .text_encoder import TextEncoder


class DiTBlock(nn.Module):
    """pre-norm 单流 block:adaLN-Zero 6 路调制(shift/scale/gate × attn/mlp)。"""

    def __init__(self, dim: int, num_heads: int, mlp_ratio: float):
        super().__init__()
        self.norm1 = nn.RMSNorm(dim, elementwise_affine=False, eps=1e-6)
        self.attn = JointAttention(dim, num_heads)
        self.norm2 = nn.RMSNorm(dim, elementwise_affine=False, eps=1e-6)
        self.mlp = SwiGLU(dim, mlp_ratio)
        self.adaLN = nn.Sequential(nn.SiLU(), nn.Linear(dim, 6 * dim, bias=True))

    def forward(self, x, c, cos, sin, key_padding_mask):
        sm, cm, gm, sp, cp, gp = self.adaLN(c).chunk(6, dim=1)
        x = x + gm.unsqueeze(1) * self.attn(
            modulate(self.norm1(x), sm, cm), cos, sin, key_padding_mask)
        x = x + gp.unsqueeze(1) * self.mlp(modulate(self.norm2(x), sp, cp))
        return x


class PixelDiT(nn.Module):
    def __init__(self, *, vocab_size: int, max_text_len: int, img_size: int = 16,
                 patch_size: int = 2, hidden_size: int = 384, depth: int = 10,
                 num_heads: int = 6, mlp_ratio: float = 4.0,
                 text_dropout_prob: float = 0.1, text_depth: int = 2,
                 pad_token_id: int = 0, in_channels: int = 4):
        super().__init__()
        if img_size % patch_size != 0:
            raise ValueError(f"img_size={img_size} 须被 patch_size={patch_size} 整除")
        self.img_size = img_size
        self.patch_size = patch_size
        self.grid = img_size // patch_size
        self.in_channels = in_channels
        self.text_dropout_prob = text_dropout_prob
        self.pad_token_id = pad_token_id

        self.patch_embed = nn.Conv2d(in_channels, hidden_size, patch_size, patch_size)
        self.text_encoder = TextEncoder(
            vocab_size, max_text_len, hidden_size, depth=text_depth,
            num_heads=num_heads, mlp_ratio=mlp_ratio, pad_token_id=pad_token_id)
        self.t_embedder = TimestepEmbedder(hidden_size)
        self.null_text = nn.Parameter(torch.zeros(1, 1, hidden_size))
        self.rope = RoPE(hidden_size // num_heads, max_text_len, self.grid)
        self.blocks = nn.ModuleList(
            DiTBlock(hidden_size, num_heads, mlp_ratio) for _ in range(depth))
        self.norm_f = nn.RMSNorm(hidden_size, elementwise_affine=False, eps=1e-6)
        self.adaLN_f = nn.Sequential(nn.SiLU(), nn.Linear(hidden_size, 2 * hidden_size))
        self.proj_f = nn.Linear(hidden_size, patch_size * patch_size * in_channels)
        self._init_weights()

    def _init_weights(self) -> None:
        def _basic(m: nn.Module) -> None:
            if isinstance(m, nn.Linear):
                nn.init.xavier_uniform_(m.weight)
                if m.bias is not None:
                    nn.init.zeros_(m.bias)

        self.apply(_basic)
        nn.init.normal_(self.text_encoder.tok_emb.weight, std=0.02)
        nn.init.normal_(self.null_text, std=0.02)
        nn.init.normal_(self.t_embedder.mlp[0].weight, std=0.02)
        nn.init.normal_(self.t_embedder.mlp[2].weight, std=0.02)
        for block in self.blocks:  # adaLN-Zero:门控零初始化,开局恒等
            nn.init.zeros_(block.adaLN[-1].weight)
            nn.init.zeros_(block.adaLN[-1].bias)
        nn.init.zeros_(self.adaLN_f[-1].weight)
        nn.init.zeros_(self.adaLN_f[-1].bias)
        nn.init.zeros_(self.proj_f.weight)  # 输出层零初始化
        nn.init.zeros_(self.proj_f.bias)

    def _encode_text(self, token_ids: torch.Tensor) -> torch.Tensor:
        seq = self.text_encoder(token_ids)
        all_pad = (token_ids == self.pad_token_id).all(dim=1)
        drop = all_pad
        if self.training and self.text_dropout_prob > 0:  # CFG 文本丢弃
            drop = all_pad | (torch.rand(token_ids.shape[0], device=seq.device)
                              < self.text_dropout_prob)
        if drop.any():
            seq = torch.where(drop.view(-1, 1, 1),
                              self.null_text.to(seq.dtype).expand_as(seq), seq)
        return seq

    def forward(self, x: torch.Tensor, t: torch.Tensor,
                token_ids: torch.Tensor) -> torch.Tensor:
        """x: (B,4,s,s) 归一化像素;t: (B,) 连续 [0,1];token_ids: (B,T) → v 预测 (B,4,s,s)。"""
        img_tok = self.patch_embed(x).flatten(2).transpose(1, 2)  # (B, G*G, D)
        txt = self._encode_text(token_ids)                        # (B, T, D)
        seq = torch.cat([txt, img_tok], dim=1)
        text_kpm = self.text_encoder.pad_mask(token_ids)
        kpm = torch.cat([
            text_kpm,
            torch.zeros(x.shape[0], img_tok.shape[1], dtype=torch.bool, device=x.device),
        ], dim=1)
        c = self.t_embedder(t.float() * 1000)
        cos, sin = self.rope.cos_sin(txt.shape[1], self.grid)
        for block in self.blocks:
            seq = block(seq, c, cos, sin, kpm)
        img_out = seq[:, txt.shape[1]:]
        shift, scale = self.adaLN_f(c).chunk(2, dim=1)
        out = self.proj_f(modulate(self.norm_f(img_out), shift, scale))
        return self.unpatchify(out)

    def forward_with_cfg(self, x: torch.Tensor, t: torch.Tensor,
                         token_ids: torch.Tensor, cfg_scale: float) -> torch.Tensor:
        """条件/无条件同批前向,v = uncond + scale * (cond - uncond)。"""
        uncond_ids = torch.full_like(token_ids, self.pad_token_id)
        out = self(torch.cat([x, x]), torch.cat([t, t]),
                   torch.cat([token_ids, uncond_ids]))
        v_cond, v_uncond = out.chunk(2, dim=0)
        return v_uncond + cfg_scale * (v_cond - v_uncond)

    def unpatchify(self, x: torch.Tensor) -> torch.Tensor:
        """(B, G*G, p*p*C) → (B, C, s, s)。"""
        p, g, c = self.patch_size, self.grid, self.in_channels
        x = x.reshape(x.shape[0], g, g, p, p, c)
        x = torch.einsum("nhwpqc->nchpwq", x)
        return x.reshape(x.shape[0], c, g * p, g * p)


def from_config(fixed: dict) -> PixelDiT:
    """从落地的固定参数构建模型(训练/生成共用,保证结构与 ckpt 自描述一致)。"""
    return PixelDiT(
        vocab_size=fixed["vocab_size"],
        max_text_len=fixed["max_seq_len"],
        img_size=fixed["output_size"],
        patch_size=fixed["patch_size"],
        hidden_size=fixed["hidden_size"],
        depth=fixed["depth"],
        num_heads=fixed["num_heads"],
        mlp_ratio=fixed["mlp_ratio"],
        text_dropout_prob=fixed["dropout_prob"],
        text_depth=fixed.get("text_depth", 2),
        pad_token_id=fixed["pad_token_id"],
    )
