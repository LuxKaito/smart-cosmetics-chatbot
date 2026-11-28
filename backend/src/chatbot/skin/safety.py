"""Chặn ảnh nhạy cảm trước mọi bước phân tích và trước khi lưu — chạy trên máy chủ, ảnh không rời máy.

Mô hình: AdamCodd/vit-base-nsfw-detector (ViT-base, Apache-2.0), bản ONNX int8 đi kèm mã nguồn ở `backend/models/skin/`.
Ngưỡng chặn 0,8 chọn để không chặn nhầm ảnh da hợp lệ: xác suất "nsfw" lớn nhất đo được trên ảnh mụn ACNE04, mặt FFHQ, ảnh khách
và ảnh sản phẩm là 0,51. Chưa đo trên ảnh nhạy cảm thật (dựa vào độ chính xác 96,5 % tác giả công bố).
"""
from __future__ import annotations

from functools import lru_cache
from pathlib import Path

import numpy as np
from PIL import Image

MODEL_FILE = "nsfw_vit_base_384_int8.onnx"
SIZE = 384
NSFW_INDEX = 1                   # id2label của mô hình: 0 = sfw, 1 = nsfw
BLOCK_FROM = 0.8
BUNDLED_DIR = Path(__file__).resolve().parents[3] / "models" / "skin"


class UnsafeImageError(Exception):
    code = "unsafe_image"
    message = ("Ảnh này không phù hợp nên LuxBerry xin phép không phân tích. Bạn gửi giúp mình ảnh chụp da mặt (nhìn thẳng, "
               "nghiêng hoặc cận vùng có mụn) để mình tư vấn nhé.")


class SafetyClassifier:
    def __init__(self, model_dir: Path):
        import onnxruntime as ort

        path = Path(model_dir) / MODEL_FILE
        if not path.exists():
            raise FileNotFoundError(f"Thiếu model {path} (tệp đi kèm mã nguồn ở backend/models/skin/).")
        self.session = ort.InferenceSession(str(path), providers=["CPUExecutionProvider"])
        self.input = self.session.get_inputs()[0].name

    def nsfw_probability(self, img: Image.Image) -> float:
        """Tiền xử lý theo `preprocessor_config.json` của mô hình (ViTImageProcessor, không ghi `resample` -> mặc định bilinear):
        resize 384x384, chia 255, chuẩn hoá (x - 0,5) / 0,5."""
        x = np.asarray(img.convert("RGB").resize((SIZE, SIZE), Image.BILINEAR), dtype=np.float32) / 255.0
        x = ((x - 0.5) / 0.5).transpose(2, 0, 1)[None]
        logits = self.session.run(None, {self.input: x})[0][0]
        e = np.exp(logits - logits.max())
        return float(e[NSFW_INDEX] / e.sum())


@lru_cache(maxsize=1)
def get_classifier() -> SafetyClassifier:
    from chatbot.core.config import get_settings

    override = Path(get_settings().skin_model_dir)
    return SafetyClassifier(override if (override / MODEL_FILE).exists() else BUNDLED_DIR)


def check_safe(img: Image.Image) -> None:
    """Ném `UnsafeImageError` khi ảnh bị xếp là nhạy cảm."""
    if get_classifier().nsfw_probability(img) >= BLOCK_FROM:
        raise UnsafeImageError()
