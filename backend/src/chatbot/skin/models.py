"""Model phát hiện từng loại tổn thương mụn (YOLO11n ONNX, 7 lớp) — nạp một lần, chạy bằng onnxruntime trên CPU.

Lớp: nhân mụn đóng / mở, sẩn viêm, mụn mủ, nang / cục, sẹo lõm, sẹo lồi — đủ để chấm mức độ trứng cá theo QĐ 75/QĐ-BYT
(`classify.byt_level`). Model do dự án tự huấn luyện trên AcneSCU (ảnh máy soi da, phi thương mại) nên kết quả trên ảnh khách là
mức ước tính; số đo và cách huấn luyện ở `ml/skin/README.md`. Trọng số theo giấy phép AGPL-3.0 (Ultralytics).
"""
from __future__ import annotations

import ast
from functools import lru_cache
from pathlib import Path

import numpy as np
from PIL import Image

INPUT = 640                     # cạnh đầu vào mặc định; mỗi model đọc cạnh thật từ chính tệp ONNX
CONF, IOU = 0.10, 0.45           # CONF chọn trên tập val: mức QĐ 75 đúng nhiều nhất mà không chấm nhẹ hơn bác sĩ
TILE_RATIO = 900 / 640          # ảnh mặt rộng hơn (cạnh đầu vào x tỉ lệ này) -> chạy thêm 2x2 ô để giữ chi tiết nốt nhỏ
MODEL_FILE = "acne_types_luxberry_y11n_1280.onnx"
BUNDLED_DIR = Path(__file__).resolve().parents[3] / "models" / "skin"      # backend/models/skin — đi kèm mã nguồn


def nms(boxes: np.ndarray, scores: np.ndarray, iou: float = IOU) -> list[int]:
    order = scores.argsort()[::-1]
    keep: list[int] = []
    while order.size:
        i = int(order[0])
        keep.append(i)
        rest = order[1:]
        xx1 = np.maximum(boxes[i, 0], boxes[rest, 0])
        yy1 = np.maximum(boxes[i, 1], boxes[rest, 1])
        xx2 = np.minimum(boxes[i, 2], boxes[rest, 2])
        yy2 = np.minimum(boxes[i, 3], boxes[rest, 3])
        inter = np.clip(xx2 - xx1, 0, None) * np.clip(yy2 - yy1, 0, None)
        area_i = (boxes[i, 2] - boxes[i, 0]) * (boxes[i, 3] - boxes[i, 1])
        area_r = (boxes[rest, 2] - boxes[rest, 0]) * (boxes[rest, 3] - boxes[rest, 1])
        order = rest[inter / (area_i + area_r - inter + 1e-9) < iou]
    return sorted(keep)


def decode_yolo(out: np.ndarray, conf: float, iou: float, scale: float, pad: tuple[float, float]) -> list[tuple]:
    """Đầu ra YOLO (4 + số lớp, N) [cx, cy, w, h, điểm từng lớp] trên ảnh letterbox -> [(x1, y1, x2, y2, score, lớp)] trên ảnh
    gốc. Mỗi ô lấy lớp điểm cao nhất; NMS không phân lớp (hai loại tổn thương không chồng lên nhau)."""
    cx, cy, w, h = out[:4]
    class_scores = out[4:]
    score, cls = class_scores.max(axis=0), class_scores.argmax(axis=0)
    keep = score >= conf
    if not keep.any():
        return []
    boxes = np.stack([cx - w / 2, cy - h / 2, cx + w / 2, cy + h / 2], axis=1)[keep]
    scores, classes = score[keep], cls[keep]
    idx = nms(boxes, scores, iou)
    boxes = (boxes[idx] - [pad[0], pad[1], pad[0], pad[1]]) / scale
    return [(*map(float, b), float(scores[i]), int(classes[i])) for b, i in zip(boxes, idx, strict=True)]


def _letterbox(img: Image.Image, size: int = INPUT) -> tuple[np.ndarray, float, tuple[int, int]]:
    w, h = img.size
    scale = size / max(w, h)
    nw, nh = round(w * scale), round(h * scale)
    canvas = Image.new("RGB", (size, size), (114, 114, 114))
    pad = ((size - nw) // 2, (size - nh) // 2)
    canvas.paste(img.resize((nw, nh), Image.BILINEAR), pad)
    x = np.asarray(canvas, dtype=np.float32).transpose(2, 0, 1)[None] / 255.0
    return x, scale, pad


class AcneDetector:
    def __init__(self, model_dir: Path, model_file: str = MODEL_FILE):
        import onnxruntime as ort

        path = Path(model_dir) / model_file
        if not path.exists():
            raise FileNotFoundError(f"Thiếu model {path} (tệp đi kèm mã nguồn ở backend/models/skin/).")
        self.session = ort.InferenceSession(str(path), providers=["CPUExecutionProvider"])
        first = self.session.get_inputs()[0]
        self.input = first.name
        side = first.shape[-1]                                   # (1, 3, H, W); model xuất kích thước động thì dùng mặc định
        self.input_size = side if isinstance(side, int) and side > 0 else INPUT
        # Ultralytics ghi tên lớp vào metadata của tệp ONNX: "{0: 'closed_comedo', 1: ...}".
        names = self.session.get_modelmeta().custom_metadata_map.get("names")
        self.names = [v for _, v in sorted(ast.literal_eval(names).items())] if names else ["acne"]

    def _run(self, img: Image.Image, conf: float) -> list[tuple]:
        x, scale, pad = _letterbox(img, self.input_size)
        out = self.session.run(None, {self.input: x})[0][0]
        return decode_yolo(out, conf, IOU, scale, pad)

    def detect(self, img: Image.Image, conf: float = CONF) -> list[tuple]:
        """[(x1, y1, x2, y2, score, lớp)] theo pixel của `img` (ảnh mặt đã cắt); tên lớp ở `self.names`. `conf` khác mặc định
        chỉ dùng khi đo mô hình."""
        found = self._run(img, conf)
        w, h = img.size
        if w > self.input_size * TILE_RATIO:
            tw, th = w // 2 + w // 8, h // 2 + h // 8
            for ox in (0, w - tw):
                for oy in (0, h - th):
                    found += [(x1 + ox, y1 + oy, x2 + ox, y2 + oy, s, c)
                              for x1, y1, x2, y2, s, c in self._run(img.crop((ox, oy, ox + tw, oy + th)), conf)]
        if not found:
            return []
        arr = np.array([f[:4] for f in found])
        scores = np.array([f[4] for f in found])
        return [found[i] for i in nms(arr, scores)]


@lru_cache(maxsize=1)
def get_detector() -> AcneDetector:
    from chatbot.core.config import get_settings

    # SKIN_MODEL_DIR (nếu có đúng tệp) được ưu tiên để thử model khác mà không dựng lại image; mặc định dùng tệp đi kèm.
    override = Path(get_settings().skin_model_dir)
    return AcneDetector(override if (override / MODEL_FILE).exists() else BUNDLED_DIR)
