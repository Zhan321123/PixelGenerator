"""模型层:前向形状、CFG、文本丢弃、RoPE 变分辨率、flow 目标与采样、Muon。"""
import pytest
import torch

from server.core.model.dit import PixelDiT, from_config
from server.core.model.flow import resolution_shift, rf_loss, sample_euler, sample_t
from server.core.model.muon import Muon, split_for_muon

TINY = dict(vocab_size=64, max_text_len=8, img_size=16, patch_size=2,
            hidden_size=64, depth=2, num_heads=4, mlp_ratio=2.0,
            text_dropout_prob=0.1, text_depth=1, pad_token_id=3)


def _tiny(**over) -> PixelDiT:
    return PixelDiT(**{**TINY, **over})


def test_forward_shape():
    m = _tiny().eval()
    x = torch.randn(2, 4, 16, 16)
    t = torch.rand(2)
    ids = torch.randint(4, 60, (2, 8))
    ids[:, -2:] = 3  # pad 位
    out = m(x, t, ids)
    assert out.shape == (2, 4, 16, 16)
    assert torch.isfinite(out).all()


def test_forward_cfg():
    m = _tiny().eval()
    x = torch.randn(3, 4, 16, 16)
    t = torch.rand(3)
    ids = torch.randint(4, 60, (3, 8))
    out = m.forward_with_cfg(x, t, ids, cfg_scale=3.0)
    assert out.shape == (3, 4, 16, 16)
    assert torch.isfinite(out).all()  # 含全 pad 的无条件路,不应 NaN


def test_resolution_configurable():
    m = _tiny(img_size=32, patch_size=4).eval()  # grid=8
    with torch.no_grad():
        out = m(torch.randn(1, 4, 32, 32), torch.rand(1), torch.randint(4, 60, (1, 8)))
    assert out.shape == (1, 4, 32, 32)


def test_text_dropout_full():
    m = _tiny(text_dropout_prob=1.0)
    m.train()
    x = torch.randn(2, 4, 16, 16)
    t = torch.rand(2)
    ids = torch.randint(4, 60, (2, 8))
    out = m(x, t, ids)
    # dropout=1.0 时文本全被 null_text 替换,不同 token 输出应一致
    ids2 = torch.randint(4, 60, (2, 8))
    out2 = m(x, t, ids2)
    assert torch.allclose(out, out2)


def test_from_config_roundtrip():
    fixed = dict(output_size=16, patch_size=2, hidden_size=64, num_heads=4,
                 mlp_ratio=2.0, dropout_prob=0.1, depth=2, text_depth=1,
                 vocab_size=64, max_seq_len=8, pad_token_id=3)
    m = from_config(fixed)
    assert m.img_size == 16 and len(m.blocks) == 2


def test_flow_loss_and_t_sampling():
    m = _tiny()
    x1 = torch.randn(4, 4, 16, 16)
    ids = torch.randint(4, 60, (4, 8))
    loss = rf_loss(m, x1, ids, shift=1.0)
    assert loss.ndim == 0 and loss.item() > 0
    t = sample_t(1000, "cpu", shift=3.0)
    assert ((t > 0) & (t < 1)).all()
    # shift>1 应把分布推向高 t 端
    assert sample_t(1000, "cpu", shift=3.0).mean() > sample_t(1000, "cpu", 1.0).mean()
    assert resolution_shift(256) == 2.0  # 32²/patch2 → 2× 基准


def test_sample_euler_restores_train_mode():
    m = _tiny()
    m.train()
    ids = torch.randint(4, 60, (2, 8))
    x1 = sample_euler(m, ids, 16, steps=4, cfg_scale=2.0, device="cpu")
    assert x1.shape == (2, 4, 16, 16)
    assert m.training is True


def test_muon_step_and_split():
    m = _tiny()
    muon_p, adamw_p = split_for_muon(m)
    names_muon = {n for n, p in m.named_parameters() if p.ndim == 2
                  and "tok_emb" not in n and "proj_f" not in n}
    assert len(muon_p) == len(names_muon)
    assert len(muon_p) + len(adamw_p) == len(list(m.parameters()))

    # 玩具问题:Muon 应使损失下降
    w = torch.nn.Parameter(torch.randn(8, 4))
    target = torch.randn(8, 4)
    opt = Muon([w], lr=0.05)
    first = None
    for _ in range(30):
        opt.zero_grad()
        loss = ((w - target) ** 2).sum()
        if first is None:
            first = loss.item()
        loss.backward()
        opt.step()
    assert loss.item() < first
