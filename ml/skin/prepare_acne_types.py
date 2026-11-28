"""Chuẩn bị dữ liệu cho mô hình phát hiện TỪNG LOẠI tổn thương mụn (chấm mức độ theo QĐ 75/QĐ-BYT cần tách loại).

Nguồn: AcneSCU (Zhang et al., "SA-RPN: A Spacial Aware Region Proposal Network for Acne Detection", IEEE JBHI 2023,
doi:10.1109/JBHI.2023.3304727): 275 ảnh mặt nhìn thẳng chụp bằng VISIA, mỗi ảnh một người, mắt / miệng đã che; 6 bác sĩ vẽ
đường viền 10 loại. Dùng bản tải lại trên Roboflow (`data/roboflow/detect-4fwbi__acnescu__v1`, nhãn YOLO dạng đa giác) cho đồ án,
PHI THƯƠNG MẠI theo điều khoản của tác giả; đã gửi yêu cầu bản chính thức tới tác giả.

Các bước:
- Giữ 7 lớp liên quan tới mụn (bỏ nám, nốt ruồi, "other" — thâm / nám đã có phép đo màu riêng), đa giác -> khung bao.
- Chia theo ảnh (mỗi ảnh một người), hạt giống 42: train / val / test = 80 / 10 / 10 %; ảnh có nang / cục (lớp hiếm, quyết định
  mức "nặng") được rải đều vào cả ba tập.
- Thu ảnh về cạnh dài 2560 px rồi cắt ô 1280 x 1280 (bước 960): ở cỡ này mặt rộng ~1900 px, gần với khung mặt mà API đưa vào
  mô hình (mặt cắt từ ảnh điện thoại, chạy 1280 px + chia ô 2 x 2). Khung bị cắt bởi mép ô chỉ giữ khi còn >= 60 % diện tích.
- Ảnh test nguyên vẹn (đã thu về 2560 px) + nhãn được giữ riêng ở `test_full/` để đo số đếm và mức độ trên cả khuôn mặt.

Chạy: ml/skin/.venv/Scripts/python.exe ml/skin/prepare_acne_types.py
"""
from __future__ import annotations

import json
import random
import re
import shutil
from pathlib import Path

from PIL import Image

HERE = Path(__file__).parent
SRC = HERE / "data" / "roboflow" / "detect-4fwbi__acnescu__v1" / "train"
OUT = HERE / "data" / "acne_types"
SRC_NAMES = ["atrophic_scar", "closed_comedo", "hypertrophic_scar", "melasma", "nevus", "nodule", "open_comedo", "other",
             "papule", "pustule"]
CLASSES = ["closed_comedo", "open_comedo", "papule", "pustule", "nodule", "atrophic_scar", "hypertrophic_scar"]
LONG_SIDE, TILE, STRIDE, KEEP_FRACTION = 2560, 1280, 960, 0.6


def read_boxes(label_file: Path) -> list[tuple[int, float, float, float, float]]:
    """Nhãn YOLO đa giác (lớp x1 y1 x2 y2 ...) -> [(lớp mới, x1, y1, x2, y2)] chuẩn hoá; bỏ các lớp không dùng."""
    boxes = []
    for line in label_file.read_text().splitlines():
        parts = line.split()
        if len(parts) < 5:
            continue
        name = SRC_NAMES[int(parts[0])]
        if name not in CLASSES:
            continue
        xs, ys = [float(v) for v in parts[1::2]], [float(v) for v in parts[2::2]]
        boxes.append((CLASSES.index(name), min(xs), min(ys), max(xs), max(ys)))
    return boxes


def split(ids_with_nodule: list[int], ids_without: list[int]) -> dict[str, list[int]]:
    rng = random.Random(42)
    out = {"train": [], "val": [], "test": []}
    for group in (ids_with_nodule, ids_without):
        group = sorted(group)
        rng.shuffle(group)
        n_val = n_test = max(1, round(len(group) * 0.1))
        out["test"] += group[:n_test]
        out["val"] += group[n_test:n_test + n_val]
        out["train"] += group[n_test + n_val:]
    return out


def tiles(width: int, height: int) -> list[tuple[int, int]]:
    def starts(size: int) -> list[int]:
        if size <= TILE:
            return [0]
        s = list(range(0, size - TILE + 1, STRIDE))
        return s if s[-1] == size - TILE else [*s, size - TILE]
    return [(x, y) for y in starts(height) for x in starts(width)]


def write_tiles(img: Image.Image, boxes, stem: str, part: str) -> int:
    W, H = img.size
    n = 0
    for ox, oy in tiles(W, H):
        lines = []
        for c, x1, y1, x2, y2 in boxes:
            px1, py1, px2, py2 = x1 * W, y1 * H, x2 * W, y2 * H
            cx1, cy1 = max(px1, ox), max(py1, oy)
            cx2, cy2 = min(px2, ox + TILE), min(py2, oy + TILE)
            area = max(px2 - px1, 1e-6) * max(py2 - py1, 1e-6)
            if cx2 <= cx1 or cy2 <= cy1 or (cx2 - cx1) * (cy2 - cy1) < KEEP_FRACTION * area:
                continue
            lines.append(f"{c} {((cx1 + cx2) / 2 - ox) / TILE:.6f} {((cy1 + cy2) / 2 - oy) / TILE:.6f} "
                         f"{(cx2 - cx1) / TILE:.6f} {(cy2 - cy1) / TILE:.6f}")
        name = f"{stem}_{ox}_{oy}"
        img.crop((ox, oy, ox + TILE, oy + TILE)).save(OUT / part / "images" / f"{name}.jpg", quality=92)
        (OUT / part / "labels" / f"{name}.txt").write_text("\n".join(lines))
        n += 1
    return n


def main() -> None:
    if OUT.exists():
        shutil.rmtree(OUT)
    images = {int(re.match(r"(\d+)_jpg", p.name).group(1)): p for p in (SRC / "images").glob("*.jpg")}
    labels = {i: read_boxes(SRC / "labels" / (p.stem + ".txt")) for i, p in images.items()}
    nodule = CLASSES.index("nodule")
    parts = split([i for i, b in labels.items() if any(c == nodule for c, *_ in b)],
                  [i for i, b in labels.items() if not any(c == nodule for c, *_ in b)])
    for part in ("train", "val", "test"):
        (OUT / part / "images").mkdir(parents=True)
        (OUT / part / "labels").mkdir(parents=True)
    (OUT / "test_full").mkdir()
    stats = {}
    for part, ids in parts.items():
        counts = [0] * len(CLASSES)
        n_tiles = 0
        for i in ids:
            img = Image.open(images[i]).convert("RGB")
            scale = LONG_SIDE / max(img.size)
            img = img.resize((round(img.width * scale), round(img.height * scale)), Image.LANCZOS)
            for c, *_ in labels[i]:
                counts[c] += 1
            n_tiles += write_tiles(img, labels[i], f"scu{i}", part)
            if part == "test":
                img.save(OUT / "test_full" / f"scu{i}.jpg", quality=92)
                (OUT / "test_full" / f"scu{i}.json").write_text(json.dumps(labels[i]))
        stats[part] = {"images": len(ids), "tiles": n_tiles, "lesions": dict(zip(CLASSES, counts, strict=True))}
    (OUT / "acne_types.yaml").write_text(
        f"path: {OUT.as_posix()}\ntrain: train/images\nval: val/images\ntest: test/images\n"
        f"names:\n" + "".join(f"  {k}: {n}\n" for k, n in enumerate(CLASSES)))
    (OUT / "split.json").write_text(json.dumps({"parts": {k: sorted(v) for k, v in parts.items()}, "stats": stats}, indent=1))
    print(json.dumps(stats, indent=1))


if __name__ == "__main__":
    main()
