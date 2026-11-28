"""Vùng da đỏ — đo màu, không dùng mô hình học máy (không có bộ dữ liệu công khai có nhãn độ đỏ; xem ml/skin/DATASETS.md).

Đổi ảnh sang CIELAB, lấy kênh a*. Nền = bách phân vị 25 của a* trên toàn vùng da; điểm ảnh là "đỏ" khi a* cao hơn nền ít nhất
`DELTA`, nên ánh sáng ngả màu phủ đều không làm tăng kết quả (còn đỏ lan đều toàn mặt thì không thấy). Chỉ xét hai má và mũi.
Mức độ là so với 434 khuôn mặt FFHQ (`ml/skin/pipeline_on_ffhq.py`), không phải thang lâm sàng: "vừa" = đỏ hơn khoảng 90 % số
mặt đó, "nhiều" = hơn khoảng 95 %. Má hồng trang điểm cũng bị tính là đỏ.
"""
from __future__ import annotations

import numpy as np
from PIL import Image

REF_PERCENTILE = 25
DELTA = 12.0
# (bách phân vị 90, 95) của tỉ lệ điểm ảnh đỏ trên 434 mặt FFHQ ở DELTA = 12: má lấy bên đỏ hơn
CHEEK_CUTS = (0.22, 0.34)
NOSE_CUTS = (0.29, 0.41)
LEVELS = ("không thấy rõ", "vừa", "nhiều")


def a_star(rgb: np.ndarray) -> np.ndarray:
    """Kênh a* của CIELAB (D65) từ ảnh sRGB uint8 (H, W, 3)."""
    c = rgb.astype(np.float32) / 255
    lin = np.where(c <= 0.04045, c / 12.92, ((c + 0.055) / 1.055) ** 2.4)
    x = (lin @ np.array([0.4124564, 0.3575761, 0.1804375], dtype=np.float32)) / 0.95047
    y = lin @ np.array([0.2126729, 0.7151522, 0.0721750], dtype=np.float32)

    def f(t: np.ndarray) -> np.ndarray:
        return np.where(t > 0.008856, np.cbrt(t), 7.787 * t + 16 / 116)

    return 500 * (f(x) - f(y))


def redness_by_region(img: Image.Image, masks: dict[str, np.ndarray], delta: float = DELTA) -> dict[str, float]:
    """Tỉ lệ điểm ảnh đỏ hơn màu da nền trong từng vùng (0..1)."""
    a = a_star(np.asarray(img.convert("RGB")))
    skin = np.zeros(a.shape, dtype=bool)
    for m in masks.values():
        skin |= m
    if not skin.any():
        return dict.fromkeys(masks, 0.0)
    red = a > np.percentile(a[skin], REF_PERCENTILE) + delta
    return {name: round(float(red[m].mean()), 4) if m.any() else 0.0 for name, m in masks.items()}


def redness_levels(by_region: dict[str, float]) -> dict[str, str]:
    """{"cheeks": mức, "nose": mức} — chỉ hai vùng được hiệu chỉnh theo mặt bằng chung."""
    cheek = max(by_region.get("right_cheek", 0.0), by_region.get("left_cheek", 0.0))
    nose = by_region.get("nose", 0.0)
    return {"cheeks": LEVELS[sum(cheek >= c for c in CHEEK_CUTS)], "nose": LEVELS[sum(nose >= c for c in NOSE_CUTS)]}
