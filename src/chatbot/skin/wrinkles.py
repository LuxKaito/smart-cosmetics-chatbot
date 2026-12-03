"""Nếp nhăn: căn mặt kiểu FFHQ -> mô hình khoanh vùng (U-Net ONNX) -> mật độ nếp nhăn ở trán / quanh mắt / quanh miệng.

Mô hình học trên ảnh FFHQ 1024x1024 (hai mắt cách nhau ~256 px) nên ảnh của khách phải được căn về đúng khung đó (theo tâm hai
mắt và điểm giữa hai khoé miệng), nếu không bề rộng nếp nhăn lệch thang. Vùng định nghĩa trong hệ toạ độ khuôn mặt (gốc = giữa
hai mắt, đơn vị = khoảng cách hai mắt), dùng chung cho lúc đo mô hình (`ml/skin/eval_wrinkle.py`) và lúc chạy thật.
"""
from __future__ import annotations

from functools import lru_cache
from pathlib import Path

import numpy as np
from PIL import Image
from scipy import ndimage as ndi

ALIGN = 1024
MODEL_FILE = "wrinkle_luxberry_unet_r34_1024.onnx"
ZONES = ("forehead", "eyes", "mouth")
ZONE_LABELS = {"forehead": "Trán", "eyes": "Quanh mắt", "mouth": "Quanh miệng"}
# (v_min, v_max, |u|_max) theo đơn vị d; v dương là xuống dưới. Lông mày nằm quanh v = -0,4.
ZONE_BOUNDS = {"forehead": (-1.60, -0.42, 1.10), "eyes": (-0.42, 0.55, 1.35), "mouth": (0.55, 2.10, 1.20)}

# Mô hình: U-Net (ResNet34) dự án tự huấn luyện trên FFHQ-Wrinkle. Các hằng số dưới đây do `ml/skin/eval_wrinkle.py` và
# `calibrate_wrinkle.py` tính trên train / val; số đo ở ml/skin/README.md.
THRESHOLD = 0.3                                       # xác suất từ đó một điểm ảnh được coi là nếp nhăn (F1 cao nhất trên val)
# Hai điểm cắt ít / vừa / nhiều của mật độ nếp nhăn mỗi vùng: bách phân vị 33 % và 67 % trên ảnh train. Riêng trán, hơn nửa số
# mặt không có nếp nào nên điểm cắt thứ nhất là bách phân vị 10 của giá trị dương.
ZONE_CUTS = {"forehead": (0.00192, 0.00868), "eyes": (0.01025, 0.02321), "mouth": (0.00532, 0.00981)}
SCALE = {"forehead": 0.969, "eyes": 0.902, "mouth": 0.933}   # mật độ mô hình -> mật độ vẽ tay (tỉ số tổng trên val)
SHOWN_ZONES: tuple[str, ...] = ZONES                  # cả ba vùng đạt điều kiện đưa vào sản phẩm
LEVELS = ("ít", "vừa", "nhiều")

# Điểm MediaPipe FaceMesh: hai khoé của mỗi mắt, hai khoé miệng
MP_EYE_A, MP_EYE_B, MP_MOUTH = (33, 133), (362, 263), (61, 291)


def anchors_from_mesh(xy: np.ndarray, width: int, height: int) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """478 điểm chuẩn hoá -> (mắt bên trái ảnh, mắt bên phải ảnh, giữa miệng) theo pixel."""
    px = np.asarray(xy, dtype=np.float64)[:, :2] * [width, height]
    a, b, mouth = px[list(MP_EYE_A)].mean(0), px[list(MP_EYE_B)].mean(0), px[list(MP_MOUTH)].mean(0)
    return (a, b, mouth) if a[0] <= b[0] else (b, a, mouth)


def ffhq_quad(eye_l: np.ndarray, eye_r: np.ndarray, mouth: np.ndarray) -> np.ndarray:
    """Bốn góc (trên-trái, dưới-trái, dưới-phải, trên-phải) của khung FFHQ trong ảnh gốc."""
    eye_l, eye_r, mouth = (np.asarray(p, dtype=np.float64) for p in (eye_l, eye_r, mouth))
    eye_avg, eye_to_eye = (eye_l + eye_r) / 2, eye_r - eye_l
    eye_to_mouth = mouth - eye_avg
    x = eye_to_eye - np.flipud(eye_to_mouth) * [-1, 1]
    x /= np.hypot(*x)
    x *= max(np.hypot(*eye_to_eye) * 2.0, np.hypot(*eye_to_mouth) * 1.8)
    y = np.flipud(x) * [-1, 1]
    c = eye_avg + eye_to_mouth * 0.1
    return np.stack([c - x - y, c - x + y, c + x + y, c + x - y])


def align(img: Image.Image, eye_l, eye_r, mouth) -> tuple[Image.Image, np.ndarray]:
    """Ảnh mặt 1024x1024 kiểu FFHQ + ba điểm mốc trong toạ độ ảnh đã căn. Phần nằm ngoài ảnh gốc để đen."""
    quad = ffhq_quad(eye_l, eye_r, mouth)
    side = float(np.hypot(*(quad[3] - quad[0])))
    src = img
    if side > ALIGN * 1.5:                                # mặt rất lớn: thu ảnh trước để không bị răng cưa
        f = ALIGN / side
        src = img.resize((max(round(img.width * f), 1), max(round(img.height * f), 1)), Image.LANCZOS)
        quad = quad * f
        eye_l, eye_r, mouth = (np.asarray(p, dtype=np.float64) * f for p in (eye_l, eye_r, mouth))
    aligned = src.transform((ALIGN, ALIGN), Image.QUAD, tuple(quad.flatten()), Image.BICUBIC)
    ex, ey = quad[3] - quad[0], quad[1] - quad[0]         # cạnh trên, cạnh trái
    pts = np.stack([np.asarray(p, dtype=np.float64) - quad[0] for p in (eye_l, eye_r, mouth)])
    return aligned, np.stack([pts @ ex / (ex @ ex), pts @ ey / (ey @ ey)], axis=1) * ALIGN


def zone_masks(points: np.ndarray, size: int = ALIGN) -> dict[str, np.ndarray]:
    """Ba vùng trán / quanh mắt / quanh miệng trên ảnh đã căn, từ (mắt trái, mắt phải, miệng) theo pixel."""
    eye_l, eye_r, mouth = (np.asarray(p, dtype=np.float64) for p in points)
    origin, d = (eye_l + eye_r) / 2, float(np.hypot(*(eye_r - eye_l)))
    u_hat = (eye_r - eye_l) / d
    v_hat = np.array([-u_hat[1], u_hat[0]])
    if (mouth - origin) @ v_hat < 0:                      # v luôn hướng về phía miệng
        v_hat = -v_hat
    ys, xs = np.mgrid[0:size, 0:size]
    u = ((xs - origin[0]) * u_hat[0] + (ys - origin[1]) * u_hat[1]) / d
    v = ((xs - origin[0]) * v_hat[0] + (ys - origin[1]) * v_hat[1]) / d
    return {z: (v >= lo) & (v < hi) & (np.abs(u) <= half) for z, (lo, hi, half) in ZONE_BOUNDS.items()}


def densities(wrinkle: np.ndarray, points: np.ndarray) -> dict[str, float]:
    """Tỉ lệ điểm ảnh nếp nhăn trong từng vùng (mặt nạ nhị phân trên ảnh đã căn)."""
    return {z: round(float(wrinkle[m].mean()), 5) if m.any() else 0.0 for z, m in zone_masks(points, wrinkle.shape[0]).items()}


class WrinkleSegmenter:
    def __init__(self, model_dir: Path, model_file: str = MODEL_FILE):
        import onnxruntime as ort

        path = Path(model_dir) / model_file
        if not path.exists():
            raise FileNotFoundError(f"Thiếu model {path} (tệp đi kèm mã nguồn ở models/skin/).")
        opts = ort.SessionOptions()
        opts.log_severity_level = 3
        self.session = ort.InferenceSession(str(path), sess_options=opts, providers=["CPUExecutionProvider"])
        self.input_name = self.session.get_inputs()[0].name

    def predict(self, aligned: Image.Image) -> np.ndarray:
        """Ảnh RGB 1024x1024 đã căn -> xác suất nếp nhăn (1024, 1024) float32."""
        x = np.asarray(aligned.convert("RGB"), dtype=np.float32).transpose(2, 0, 1)[None] / 255
        return self.session.run(None, {self.input_name: np.ascontiguousarray(x)})[0][0, 0]


@lru_cache(maxsize=1)
def get_segmenter() -> WrinkleSegmenter:
    from chatbot.core.config import get_settings
    from chatbot.skin.models import BUNDLED_DIR

    override = Path(get_settings().skin_model_dir)
    return WrinkleSegmenter(override if (override / MODEL_FILE).exists() else BUNDLED_DIR)


def measure(img: Image.Image, xy: np.ndarray) -> dict | None:
    """Mật độ nếp nhăn (đã quy đổi về thang mặt nạ vẽ tay) của các vùng được hiển thị, trên ảnh CHÍNH DIỆN, kèm `lines`: từng
    nếp mô hình tô, toạ độ chuẩn hoá theo ảnh để trang kết quả vẽ.
    None khi chưa có vùng nào được đưa vào sản phẩm hoặc thiếu tệp model — nếp nhăn là số đo bổ sung, không chặn kết quả."""
    if not SHOWN_ZONES:
        return None
    try:
        segmenter = get_segmenter()
    except FileNotFoundError:
        return None
    anchors = anchors_from_mesh(xy, *img.size)
    aligned, points = align(img, *anchors)
    mask = segmenter.predict(aligned) > THRESHOLD
    raw = densities(mask, points)
    return {"density": {z: round(raw[z] * SCALE[z], 5) for z in SHOWN_ZONES},
            "lines": wrinkle_lines(mask, points, ffhq_quad(*anchors), img.size)}


MAX_LINES = 80                    # số nếp vẽ tối đa trên ảnh (dài nhất trước)
MIN_LINE = 14                     # nếp ngắn hơn (pixel ảnh đã căn 1024) không vẽ: thường là lông, nốt ruồi, nhiễu


def wrinkle_lines(mask: np.ndarray, points: np.ndarray, quad: np.ndarray, size: tuple[int, int]) -> list[list[list[float]]]:
    """Từng nếp nhăn mô hình tô (đúng mặt nạ dùng để tính mật độ, chỉ trong ba vùng đo) thành một đường gấp khúc theo trục dọc
    của nếp, đưa về toạ độ chuẩn hoá của ảnh gốc qua khung FFHQ `quad`. Để trang kết quả vẽ lên ảnh, không dùng để tính."""
    side = mask.shape[0]
    inside = np.zeros_like(mask, dtype=bool)
    for zone in zone_masks(points, side).values():
        inside |= zone
    labels, count = ndi.label(mask & inside, structure=np.ones((3, 3)))
    if not count:
        return []
    origin, ex, ey = quad[0], quad[3] - quad[0], quad[1] - quad[0]
    width, height = size
    found = []
    for index, box in enumerate(ndi.find_objects(labels), start=1):
        ys, xs = np.nonzero(labels[box] == index)
        if len(xs) < 8:
            continue
        pts = np.stack([xs + box[1].start, ys + box[0].start], axis=1).astype(np.float64)
        center = pts.mean(axis=0)
        axis = np.linalg.svd(pts - center, full_matrices=False)[2][0]
        t = (pts - center) @ axis
        length = float(t.max() - t.min())
        if length < MIN_LINE:
            continue
        edges = np.linspace(t.min(), t.max(), int(np.clip(length // 12, 2, 12)) + 1)
        line = [pts[(t >= a) & (t <= b)].mean(axis=0) for a, b in zip(edges[:-1], edges[1:], strict=True) if ((t >= a) & (t <= b)).any()]
        found.append((length, line))
    found.sort(key=lambda item: -item[0])
    out = []
    for _, line in found[:MAX_LINES]:
        original = [origin + (x / side) * ex + (y / side) * ey for x, y in line]
        out.append([[round(float(px / width), 4), round(float(py / height), 4)] for px, py in original])
    return out


def wrinkle_levels(density: dict[str, float]) -> dict[str, str]:
    """Mức ít / vừa / nhiều của từng vùng có số đo, so với 800 khuôn mặt train của FFHQ-Wrinkle (mọi lứa tuổi)."""
    return {z: LEVELS[sum(density[z] >= c for c in ZONE_CUTS[z])] for z in SHOWN_ZONES if z in density}
