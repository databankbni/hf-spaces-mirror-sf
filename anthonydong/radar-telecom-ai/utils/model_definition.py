# ==============================================================================
# model_definition.py - Kiến trúc model RadarClassifierV5
# ==============================================================================
# Trích xuất nguyên bản từ notebook modle_code.ipynb (Kaggle).
# Model sử dụng Coordinate Attention + Depthwise Separable Conv.
# Tổng số tham số: ~98K (< 100K theo yêu cầu đề tài).
# ==============================================================================

import torch
import torch.nn as nn


class DeepCoordinateAttention(nn.Module):
    """
    Coordinate Attention module.
    Tách attention theo chiều Height và Width riêng biệt,
    giúp model tập trung vào vị trí quan trọng của tín hiệu.
    """
    def __init__(self, channels, reduction=4):
        super().__init__()
        mid = max(8, channels // reduction)
        self.pool_h = nn.AdaptiveAvgPool2d((None, 1))
        self.pool_w = nn.AdaptiveAvgPool2d((1, None))
        self.conv1 = nn.Conv2d(channels, mid, 1, bias=False)
        self.bn1 = nn.BatchNorm2d(mid)
        self.act = nn.SiLU()
        self.conv_h = nn.Conv2d(mid, channels, 1)
        self.conv_w = nn.Conv2d(mid, channels, 1)

    def forward(self, x):
        identity = x
        n, c, h, w = x.size()
        x_h = self.pool_h(x)
        x_w = self.pool_w(x).permute(0, 1, 3, 2)
        y = torch.cat([x_h, x_w], dim=2)
        y = self.act(self.bn1(self.conv1(y)))
        h_attn, w_attn = torch.split(y, [h, w], dim=2)
        out = identity * torch.sigmoid(self.conv_h(h_attn)) * torch.sigmoid(
            self.conv_w(w_attn.permute(0, 1, 3, 2))
        )
        return out


class OptimizedBlock(nn.Module):
    """
    Block tối ưu sử dụng:
    - Pointwise Conv (1x1) để expand channels
    - Depthwise Conv (3x3) để trích xuất đặc trưng
    - Coordinate Attention
    - Pointwise Conv (1x1) để project channels
    - Skip connection (residual)
    """
    def __init__(self, in_ch, out_ch, stride, expand=2):
        super().__init__()
        mid = in_ch * expand
        self.identity = stride == 1 and in_ch == out_ch
        self.block = nn.Sequential(
            nn.Conv2d(in_ch, mid, 1, bias=False),
            nn.BatchNorm2d(mid),
            nn.SiLU(),
            nn.Conv2d(mid, mid, 3, stride, 1, groups=mid, bias=False),
            nn.BatchNorm2d(mid),
            nn.SiLU(),
            DeepCoordinateAttention(mid),
            nn.Conv2d(mid, out_ch, 1, bias=False),
            nn.BatchNorm2d(out_ch),
        )
        if not self.identity:
            self.shortcut = nn.Sequential(
                nn.Conv2d(in_ch, out_ch, 1, stride, bias=False),
                nn.BatchNorm2d(out_ch),
            )

    def forward(self, x):
        return self.block(x) + (x if self.identity else self.shortcut(x))


class RadarClassifierV5(nn.Module):
    """
    Kiến trúc chính để phân loại tín hiệu Radar & Viễn thông.
    
    Pipeline:
        Input (3, 224, 224) 
        → Stem (Conv 3→16, stride 2) 
        → Body (5 OptimizedBlocks: 16→24→32→48→64→68)
        → Head (GAP → FC 68→256 → FC 256→num_classes)
    
    Args:
        num_classes (int): Số lượng class cần phân loại (12 class)
    """
    def __init__(self, num_classes):
        super().__init__()
        self.stem = nn.Sequential(
            nn.Conv2d(3, 16, 3, 2, 1, bias=False),
            nn.BatchNorm2d(16),
            nn.SiLU(),
        )
        self.body = nn.Sequential(
            OptimizedBlock(16, 24, 2),
            OptimizedBlock(24, 32, 2),
            OptimizedBlock(32, 48, 2),
            OptimizedBlock(48, 64, 2),
            OptimizedBlock(64, 68, 1),
        )
        self.head = nn.Sequential(
            nn.AdaptiveAvgPool2d(1),
            nn.Flatten(),
            nn.Dropout(0.3),
            nn.Linear(68, 256),
            nn.SiLU(),
            nn.Dropout(0.2),
            nn.Linear(256, num_classes),
        )

    def forward(self, x):
        return self.head(self.body(self.stem(x)))
