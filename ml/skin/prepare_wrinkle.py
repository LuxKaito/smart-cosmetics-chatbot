"""Chuẩn bị dữ liệu nếp nhăn: FFHQ-Wrinkle (Kim et al., ICPR 2024 — 1.000 mặt nạ vẽ tay, CC BY-NC-SA 4.0).

Vào (đã tải sẵn vào `data/ffhq_wrinkle/`):
  raw/manual_wrinkle_masks.zip -> masks/manual_wrinkle_masks/<id>.png   (1024x1024, 0 / 255)
  raw/test_file_lists.txt      -> 100 mã ảnh tác giả dùng để đo (giữ nguyên làm TEST để so được với bài báo)
  raw/ffhq-dataset-v1.json     -> siêu dữ liệu FFHQ: 68 điểm mốc khuôn mặt trên ảnh 1024 đã căn chỉnh

Làm:
  1. Tải 1.000 ảnh FFHQ 1024x1024 đúng mã (bản sao trên Hugging Face `marcosv/ffhq-dataset`, PartN = mã // 10000 + 1).
  2. Chia: test = 100 ảnh của tác giả; 900 ảnh còn lại -> train 800 / val 100, hạt giống 42.
  3. Lấy ba điểm mốc mỗi ảnh (tâm mắt trái, tâm mắt phải, tâm miệng) để chia vùng trán / quanh mắt / quanh miệng.
  4. Ghi `split.json`.

Chạy (từ thư mục gốc repo):  backend/.venv/Scripts/python.exe ml/skin/prepare_wrinkle.py
"""
from __future__ import annotations

import json
import random
import subprocess
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np
from PIL import Image

DATA = Path(__file__).parent / "data" / "ffhq_wrinkle"
MASKS = DATA / "masks" / "manual_wrinkle_masks"
IMAGES = DATA / "images"
MIRROR = "https://huggingface.co/datasets/marcosv/ffhq-dataset/resolve/main/Part{part}/{id}.png"
SEED, N_VAL = 42, 100


def fetch(image_id: str) -> bool:
    out = IMAGES / f"{image_id}.png"
    if out.exists() and out.stat().st_size > 200_000:
        return True
    url = MIRROR.format(part=int(image_id) // 10000 + 1, id=image_id)
    for _ in range(4):                                   # curl -4: IPv6 trên máy này hay treo
        subprocess.run(["curl", "-4", "-s", "-L", "-m", "180", "-o", str(out), url], check=False)
        if out.exists() and out.stat().st_size > 200_000:
            return True
    return False


def landmarks(ids: set[str]) -> dict[str, dict]:
    """Tệp JSON 267 MB nằm trên một dòng: cắt đúng đoạn `face_landmarks` của từng mã thay vì dựng cả cây JSON trong RAM.
    "image.face_landmarks" đứng trước "in_the_wild.face_landmarks" trong mỗi bản ghi nên lần xuất hiện đầu là của ảnh 1024."""
    text = (DATA / "raw" / "ffhq-dataset-v1.json").read_text(encoding="utf-8")
    found, field = {}, '"face_landmarks": '
    for i in sorted(ids):
        start = text.index(f'"{int(i)}": {{"category"')
        assert f'"file_path": "images1024x1024/{i}.png"' in text[start:start + 1500], i
        a = text.index(field, start) + len(field)
        pts = np.asarray(json.loads(text[a:text.index("]]", a) + 2]), dtype=np.float32)
        assert pts.shape == (68, 2), (i, pts.shape)
        found[i] = {"eye_l": pts[36:42].mean(0).round(1).tolist(), "eye_r": pts[42:48].mean(0).round(1).tolist(),
                    "mouth": ((pts[48] + pts[54]) / 2).round(1).tolist()}      # hai khoé miệng, như cách FFHQ căn ảnh
    return found


def main() -> None:
    ids = sorted(p.stem for p in MASKS.glob("*.png"))
    test = set((DATA / "raw" / "test_file_lists.txt").read_text().split())
    assert len(ids) == 1000 and len(test) == 100 and test <= set(ids)

    IMAGES.mkdir(exist_ok=True)
    with ThreadPoolExecutor(8) as pool:
        ok = list(pool.map(fetch, ids))
    missing = [i for i, good in zip(ids, ok, strict=True) if not good]
    assert not missing, f"chưa tải được {len(missing)} ảnh: {missing[:10]}"
    for i in ids:                                         # ảnh hỏng / sai cỡ thì dừng ngay
        with Image.open(IMAGES / f"{i}.png") as im:
            assert im.size == (1024, 1024), (i, im.size)

    rest = [i for i in ids if i not in test]
    random.Random(SEED).shuffle(rest)
    val = set(rest[:N_VAL])
    marks = landmarks(set(ids))
    assert len(marks) == 1000, len(marks)
    split = {i: {"split": "test" if i in test else "val" if i in val else "train", **marks[i],
                 "wrinkle_fraction": round(float((np.asarray(Image.open(MASKS / f"{i}.png")) > 0).mean()), 5)} for i in ids}
    (DATA / "split.json").write_text(json.dumps(split, indent=1), encoding="utf-8")
    for name in ("train", "val", "test"):
        rows = [v for v in split.values() if v["split"] == name]
        print(name, len(rows), "ảnh · tỉ lệ điểm ảnh nếp nhăn trung bình", round(float(np.mean([r["wrinkle_fraction"] for r in rows])), 5),
              "· ảnh không có nếp nhăn", sum(r["wrinkle_fraction"] == 0 for r in rows))


if __name__ == "__main__":
    main()
