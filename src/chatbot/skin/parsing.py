"""Phân vùng khuôn mặt (face parsing): điểm ảnh nào là da, điểm ảnh nào là môi, mắt, mày, tóc, mũ, tai, áo, nền.

Ảnh cận không có điểm mốc nên trước đây chỉ lọc bằng màu da: môi, lợi, mí mắt, tóc dưới đèn, mũ len đỏ đều lọt qua và bị khoanh
thành mụn / sẹo / thâm. Khung tổn thương và vết thâm bị bỏ khi tâm nằm trên mày, mắt, kính, tai, khuyên tai, miệng,
môi, vòng cổ: các lớp này mô hình nhận ra chắc chắn cả trên ảnh cận, và hầu như không có nốt mụn thật (đo trên ảnh có
nhãn bác sĩ). Nền, tóc, mũ, áo KHÔNG dùng để lọc: trên ảnh cận sát da, mô hình hay gọi nhầm trán / má trần là "mũ" hoặc
"nền" và làm mất mụn thật.

Mô hình: BiSeNet ResNet18 (`github.com/yakhyo/face-parsing`, mã nguồn MIT), huấn luyện trên CelebAMask-HQ (chỉ dùng phi thương mại),
bản ONNX đi kèm mã nguồn ở `models/skin/`. Tiền xử lý theo `onnx_inference.py` của tác giả: resize 512 x 512, chia 255, chuẩn hoá
mean / std ImageNet; đầu ra 19 lớp, lấy argmax. Thiếu tệp mô hình thì không lọc (giữ nguyên cách cũ) và ghi log.
"""
from __future__ import annotations

import logging
from functools import lru_cache
from pathlib import Path

import numpy as np
from PIL import Image

log = logging.getLogger(__name__)

MODEL_FILE = "face_parsing_bisenet_r18.onnx"
SIZE = 512
MEAN = np.array([0.485, 0.456, 0.406], dtype=np.float32)
STD = np.array([0.229, 0.224, 0.225], dtype=np.float32)
# 0 nền · 1 da · 2-3 mày · 4-5 mắt · 6 kính · 7-8 tai · 9 khuyên tai · 10 mũi · 11 miệng · 12-13 môi · 14 cổ · 15 vòng cổ ·
# 16 áo · 17 tóc · 18 mũ
NOT_SKIN = (2, 3, 4, 5, 6, 7, 8, 9, 11, 12, 13, 15)
BUNDLED_DIR = Path(__file__).resolve().parents[3] / "models" / "skin"


class FaceParser:
    def __init__(self, model_dir: Path):
        import onnxruntime as ort

        path = Path(model_dir) / MODEL_FILE
        if not path.exists():
            raise FileNotFoundError(f"Thiếu model {path} (tệp đi kèm mã nguồn ở models/skin/).")
        self.session = ort.InferenceSession(str(path), providers=["CPUExecutionProvider"])
        self.input = self.session.get_inputs()[0].name

    def labels(self, img: Image.Image) -> np.ndarray:
        """Nhãn (H, W) uint8 theo đúng cỡ `img`."""
        x = (np.asarray(img.convert("RGB").resize((SIZE, SIZE), Image.BILINEAR), dtype=np.float32) / 255.0 - MEAN) / STD
        out = self.session.run(None, {self.input: x.transpose(2, 0, 1)[None]})[0]
        small = Image.fromarray(out[0].argmax(0).astype(np.uint8))
        return np.asarray(small.resize(img.size, Image.NEAREST))


@lru_cache(maxsize=1)
def get_parser() -> FaceParser | None:
    from chatbot.core.config import get_settings

    override = Path(get_settings().skin_model_dir)
    try:
        return FaceParser(override if (override / MODEL_FILE).exists() else BUNDLED_DIR)
    except FileNotFoundError as e:
        log.warning("%s Bỏ qua bước lọc theo vùng da.", e)
        return None


def skin_area(img: Image.Image) -> np.ndarray | None:
    """Mask bool (H, W): False ở mày, mắt, kính, tai, miệng, môi, vòng cổ. None khi không có mô hình (không lọc)."""
    parser = get_parser()
    return None if parser is None else ~np.isin(parser.labels(img), NOT_SKIN)


def on_skin(area: np.ndarray | None, x: float, y: float) -> bool:
    """Điểm chuẩn hoá (x, y) có nằm trên da không; không có mask thì coi là có (không lọc)."""
    if area is None:
        return True
    h, w = area.shape
    return bool(area[min(int(y * h), h - 1), min(int(x * w), w - 1)])
