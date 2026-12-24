"""像素空间 DiT:模型层(纯 PyTorch,不依赖 FastAPI/DB)。

现代件组合(2025 共识):RMSNorm + QK-Norm + 2D 轴 RoPE + SwiGLU + adaLN-Zero;
文本 token 与图像 patch token 单流拼接(in-context 条件注入)。
"""
from .dit import PixelDiT

__all__ = ["PixelDiT"]
