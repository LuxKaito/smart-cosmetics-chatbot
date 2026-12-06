"""Vết thâm đỏ / thâm đen — đo màu (CIELAB) so với vùng da xung quanh của chính người đó, không dùng mô hình học máy.

- Vùng xét: ảnh có khuôn mặt -> trán, hai má, cằm theo điểm mốc; ảnh cận da -> mảng da liền lớn nhất (khung màu da YCrCb, đã co viền).
- Nền của da = trung bình Gaussian trên vùng xét: rộng (10 % cạnh ảnh) cho kênh đỏ a*, hẹp (3 %) cho độ sáng L*.
- Thâm đỏ: a* cao hơn nền > RED_MIN, bỏ mảng đỏ bất thường (> RED_MAX: môi, vành tai) và mảng trùng nốt mụn đã khoanh.
- Thâm đen: L* tối hơn nền > DARK_MIN, không đỏ hơn, hơi vàng hơn nền, không lổn nhổn (râu, tóc), không dài mảnh (mép bóng đổ).
Da bình thường cũng có chỗ đỏ hơn xung quanh, nên kết quả chỉ dùng để khoanh chỗ cho khách xem, không đưa vào loại da, lời khuyên
hay routine. Giới hạn: đỏ lan đều cả vùng thì không thấy; ảnh cận da bỏ vùng sát rìa (EDGE_MIN) nên có thể sót vết ở mép.
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np
from PIL import Image
from scipy import ndimage as ndi
from scipy.spatial import ConvexHull, QhullError

from chatbot.skin.quality import skin_mask

WORK = 1024
RED_SIGMA, DARK_SIGMA = 0.10, 0.03           # bề rộng "nền", theo cạnh dài của ảnh
RED_MIN, RED_MAX = 5.5, 10.0                 # đơn vị a*
DARK_MIN, DARK_MIN_DB = 9.0, 0.5             # đơn vị L*, b*
MIN_AREA, MAX_RED, MAX_DARK = 0.00006, 0.012, 0.0015      # diện tích mảng / diện tích ảnh
MAX_MARKS = 12                               # mỗi ảnh chỉ hiện chừng này vùng đậm nhất: nhiều vùng nhạt là bóng đổ, nếp da
EDGE_MIN = 0.035                             # ảnh cận da: tâm vùng phải cách rìa vùng da ít nhất chừng này (theo cạnh dài)
FACE_REGIONS = ("forehead", "left_cheek", "right_cheek", "chin")


def lab(rgb: np.ndarray) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """(L*, a*, b*) CIELAB (D65) từ ảnh sRGB (H, W, 3)."""
    c = rgb.astype(np.float32) / 255
    lin = np.where(c <= 0.04045, c / 12.92, ((c + 0.055) / 1.055) ** 2.4)
    m = np.array([[0.4124564, 0.3575761, 0.1804375], [0.2126729, 0.7151522, 0.0721750], [0.0193339, 0.1191920, 0.9503041]],
                 dtype=np.float32)
    xyz = lin @ m.T / np.array([0.95047, 1.0, 1.08883], dtype=np.float32)
    f = np.where(xyz > 0.008856, np.cbrt(xyz), 7.787 * xyz + 16 / 116)
    return 116 * f[..., 1] - 16, 500 * (f[..., 0] - f[..., 1]), 200 * (f[..., 1] - f[..., 2])


def masked_blur(v: np.ndarray, mask: np.ndarray, sigma: float, factor: int = 4) -> np.ndarray:
    """Làm mờ Gaussian chỉ trên `mask` (chuẩn hoá theo trọng số), tính ở độ phân giải 1/`factor` cho nhanh — nền vốn rất mượt."""
    h, w = v.shape
    hp, wp = -(-h // factor) * factor, -(-w // factor) * factor
    m = mask.astype(np.float32)

    def pool(x: np.ndarray) -> np.ndarray:
        x = np.pad(x, ((0, hp - h), (0, wp - w)))
        return x.reshape(hp // factor, factor, wp // factor, factor).mean(axis=(1, 3))

    num = ndi.gaussian_filter(pool(v * m), sigma / factor)
    den = ndi.gaussian_filter(pool(m), sigma / factor)
    return ndi.zoom(num / np.maximum(den, 1e-4), factor, order=1)[:h, :w]


@dataclass
class Maps:
    """Độ lệch màu so với nền trên ảnh thu nhỏ; `busy` = độ "lổn nhổn" so với trung vị của da."""
    da: np.ndarray
    dL: np.ndarray
    db: np.ndarray
    area: np.ndarray
    busy: np.ndarray
    image_size: tuple[int, int]
    depth: np.ndarray | None = None             # ảnh cận da: khoảng cách tới rìa vùng da / cạnh dài


def deviation_maps(img: Image.Image, xy: np.ndarray | None = None) -> Maps | None:
    """None khi vùng da xét quá nhỏ (dưới 2 % ảnh)."""
    scale = min(1.0, WORK / max(img.size))
    small = img.resize((round(img.width * scale), round(img.height * scale)), Image.BILINEAR) if scale < 1 else img
    rgb = np.asarray(small.convert("RGB"), dtype=np.float32)
    h, w = rgb.shape[:2]
    skin = ndi.binary_fill_holes(skin_mask(small))                  # chính vết thâm có thể lọt ra ngoài khung màu da
    if xy is not None:
        from chatbot.skin.regions import region_masks

        masks = region_masks(np.asarray(xy, dtype=np.float64)[:, :2], w, h)
        area = ndi.binary_erosion(np.logical_or.reduce([masks[r] for r in FACE_REGIONS]) & skin, iterations=2)
    else:
        area = ndi.binary_erosion(skin, iterations=max(3, round(0.012 * max(h, w))))
        labels, n = ndi.label(area)
        if not n:
            return None
        area = labels == (np.argmax(np.bincount(labels.ravel())[1:]) + 1)
    if area.sum() < 0.02 * h * w:
        return None
    L, a, b = (ndi.gaussian_filter(c, 1.2) for c in lab(rgb))
    side = max(h, w)
    gray = rgb.mean(axis=2)
    texture = np.abs(gray - ndi.gaussian_filter(gray, 1.5))
    return Maps(da=a - masked_blur(a, area, RED_SIGMA * side), dL=L - masked_blur(L, area, DARK_SIGMA * side),
                db=b - masked_blur(b, area, DARK_SIGMA * side), area=area,
                busy=texture / max(float(np.median(texture[area])), 1e-3), image_size=img.size,
                depth=None if xy is not None else ndi.distance_transform_edt(area) / side)


def find_marks(maps: Maps, acne_boxes=(), red_min: float = RED_MIN, dark_min: float = DARK_MIN) -> list[dict]:
    """[{kind: "red" | "dark", outline: [[x, y]...] chuẩn hoá theo ảnh, area, strength}], đậm nhất trước.
    `acne_boxes`: khung nốt mụn (pixel ảnh gốc) — vùng đỏ trùng nốt mụn không khoanh lại lần nữa."""
    h, w = maps.area.shape
    W, H = maps.image_size
    candidates = {"red": maps.area & (maps.da > red_min), "dark": maps.area & (maps.dL < -dark_min) & (maps.da < red_min)}
    out = []
    for kind, mask in candidates.items():
        labels, _ = ndi.label(ndi.binary_opening(mask, iterations=1))
        for i, sl in enumerate(ndi.find_objects(labels), start=1):
            blob = labels[sl] == i
            area = blob.sum() / (h * w)
            if not MIN_AREA <= area <= (MAX_RED if kind == "red" else MAX_DARK):
                continue
            ys, xs = np.nonzero(blob)
            ys, xs = ys + sl[0].start, xs + sl[1].start
            if kind == "red":
                strength = float(maps.da[ys, xs].mean())
                if strength > RED_MAX:
                    continue
            else:
                strength = float(-maps.dL[ys, xs].mean())
                core = ndi.binary_erosion(blob, iterations=2)          # lõi: bỏ viền, nơi màu đổi đột ngột ở mọi vết
                cy_, cx_ = np.nonzero(core) if core.any() else np.nonzero(blob)
                if maps.busy[cy_ + sl[0].start, cx_ + sl[1].start].mean() > 2.0 or maps.db[ys, xs].mean() < DARK_MIN_DB:
                    continue                                          # râu / tóc lổn nhổn cả lõi; bóng đổ thì không vàng hơn
                if len(xs) > 2:
                    small_axis, long_axis = np.linalg.eigvalsh(np.cov(np.stack([xs, ys])))
                    if long_axis > 9 * max(small_axis, 1e-6):
                        continue
            if maps.depth is not None and maps.depth[int(ys.mean()), int(xs.mean())] < EDGE_MIN:
                continue                                              # sát rìa vùng da: vành tai, mép môi, mép kính
            cx, cy = xs.mean() / w * W, ys.mean() / h * H
            if any(x1 <= cx <= x2 and y1 <= cy <= y2 for x1, y1, x2, y2, *_ in acne_boxes):
                continue
            pts = np.stack([xs, ys], 1).astype(float)
            try:
                pts = pts[ConvexHull(pts).vertices]
            except (QhullError, ValueError):
                pass
            out.append({"kind": kind, "outline": (pts / [w, h]).round(4).tolist(), "area": round(float(area), 5),
                        "strength": round(strength, 1)})
    return sorted(out, key=lambda m: -m["strength"])[:MAX_MARKS]


def detect_marks(img: Image.Image, xy: np.ndarray | None = None, acne_boxes=()) -> list[dict]:
    maps = deviation_maps(img, xy)
    return find_marks(maps, acne_boxes) if maps else []
