"""Chuẩn bị 100 ảnh kiểm thử phân tích da từ ACNE04 (Wu et al., ICCV 2019): ảnh da mặt có mụn thật, mức độ và số nốt do chuyên
gia chấm. Mô hình mụn đang dùng KHÔNG học bộ này.

- Chọn 25 ảnh mỗi mức (levle0..3, thang Hayashi), chỉ ảnh gốc cạnh dài >= 2000 px (ảnh khách chụp bằng điện thoại), hạt giống 42.
- Xử lý ảnh đúng như trình duyệt (`frontend/src/lib/skin/image.ts`): thu về cạnh dài tối đa 3000 px (không phóng to), JPEG 0,92.
- Điểm mốc khuôn mặt: MediaPipe Face Landmarker với ĐÚNG tệp `face_landmarker.task` mà trang web chạy; không thấy mặt -> null
  (API phân tích như ảnh cận da).

Môi trường riêng (mediapipe chưa có bản cho Python 3.13):
  uv venv ml/skin/.venv-mp --python 3.12 && uv pip install --python ml/skin/.venv-mp/Scripts/python.exe mediapipe pillow numpy
Chạy:  ml/skin/.venv-mp/Scripts/python.exe ml/skin/prepare_test_100.py [test | dev]
Ra:    ml/skin/data/acne04/<tập>_100/<tên>.jpg + <tập>_100.json

Hai tập không trùng ảnh: `dev` dùng để tìm lỗi và chỉnh; `test` chỉ để đo lần cuối.
"""
from __future__ import annotations

import io
import json
import random
import sys
from collections import defaultdict
from pathlib import Path

import mediapipe as mp
import numpy as np
from mediapipe.tasks import python as mp_python
from mediapipe.tasks.python import vision
from PIL import Image, ImageOps

HERE = Path(__file__).parent
SRC = HERE / "data" / "acne04" / "Classification"
MODEL = HERE.parents[2] / "Smart-Cosmetics-Frontend" / "public" / "models" / "face_landmarker.task"
PER_LEVEL, MIN_SIDE, MAX_SIDE, JPEG_QUALITY = 25, 2000, 3000, 92
SEEDS = {"test": 42, "dev": 7}


def expert_labels() -> dict[str, tuple[int, int]]:
    """{tệp: (mức, số nốt)} từ các tệp chia tập của tác giả (mỗi ảnh xuất hiện ở test và trainval của cùng một lần chia)."""
    out = {}
    for f in ("NNEW_test_0.txt", "NNEW_trainval_0.txt"):
        for line in (SRC / f).read_text().splitlines():
            if line.strip():
                name, level, count = line.split()
                out[name] = (int(level), int(count))
    return out


def as_browser_sends(path: Path) -> bytes:
    img = ImageOps.exif_transpose(Image.open(path)).convert("RGB")
    scale = min(1.0, MAX_SIDE / max(img.size))
    if scale < 1:
        img = img.resize((round(img.width * scale), round(img.height * scale)), Image.LANCZOS)
    buf = io.BytesIO()
    img.save(buf, "JPEG", quality=JPEG_QUALITY)
    return buf.getvalue()


def main(part: str) -> None:
    out_dir = HERE / "data" / "acne04" / f"{part}_100"
    taken = set()
    if part != "test":
        taken = set(json.loads((HERE / "data" / "acne04" / "test_100.json").read_text(encoding="utf-8")))
    labels = expert_labels()
    by_level: dict[int, list[str]] = defaultdict(list)
    for name, (level, _) in sorted(labels.items()):
        if name not in taken and max(Image.open(SRC / "JPEGImages" / name).size) >= MIN_SIDE:
            by_level[level].append(name)
    rng = random.Random(SEEDS[part])
    chosen = [n for level in sorted(by_level) for n in rng.sample(by_level[level], min(PER_LEVEL, len(by_level[level])))]

    out_dir.mkdir(parents=True, exist_ok=True)
    options = vision.FaceLandmarkerOptions(base_options=mp_python.BaseOptions(model_asset_buffer=MODEL.read_bytes()), num_faces=1)
    meta = {}
    with vision.FaceLandmarker.create_from_options(options) as landmarker:
        for name in chosen:
            data = as_browser_sends(SRC / "JPEGImages" / name)
            (out_dir / name).write_bytes(data)
            rgb = np.asarray(Image.open(io.BytesIO(data)).convert("RGB"))
            found = landmarker.detect(mp.Image(image_format=mp.ImageFormat.SRGB, data=rgb))
            marks = [[round(p.x, 5), round(p.y, 5), round(p.z, 5)] for p in found.face_landmarks[0]] if found.face_landmarks else None
            level, count = labels[name]
            meta[name] = {"level": level, "expert_count": count, "size": list(Image.open(io.BytesIO(data)).size), "landmarks": marks}
    (out_dir.parent / f"{part}_100.json").write_text(json.dumps(meta), encoding="utf-8")
    faces = sum(m["landmarks"] is not None for m in meta.values())
    print(f"{len(meta)} ảnh -> {out_dir} | thấy khuôn mặt: {faces} | còn lại phân tích như ảnh cận da")


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "test")
