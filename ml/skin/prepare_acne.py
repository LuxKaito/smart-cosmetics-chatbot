"""Chuẩn bị dữ liệu mụn: ảnh ACNE04 (Wu et al., ICCV 2019) + nhãn Acne04-v2 (Gazeau et al., MICCAI 2024).

Ra `data/acne_yolo/`:
  images/{train,val,test}/*.jpg   ảnh đã thu về cạnh dài 1600 px, JPEG 92
  labels/{train,val,test}/*.txt   nhãn YOLO (một lớp "acne"): ô vuông ngoại tiếp hình tròn tâm + bán kính của v2
  lesions.json                    {tệp: {split, level, size, lesions: [[cx, cy, r], ...]}} theo pixel ảnh đã thu — cho bộ chấm
  acne.yaml                       khai báo cho ultralytics
  split_report.json               số ảnh / số nốt từng tập, các ảnh trùng đã loại khỏi train / val

Chia tập: TEST = phần v2 nằm trong `NNEW_test_0.txt` (cách chia chính thức số 0 của tác giả ACNE04, để so được với bài báo);
phần còn lại chia train / val = 85 / 15 phân tầng theo mức độ nặng, hạt giống 42. Test không dùng khi chọn mô hình.

Chạy (từ thư mục gốc repo):  uv run --project backend python ml/skin/prepare_acne.py
"""
from __future__ import annotations

import json
import random
from collections import Counter, defaultdict
from pathlib import Path

import numpy as np
from PIL import Image, ImageOps

ROOT = Path(__file__).parent / "data"
SRC_IMAGES = ROOT / "acne04" / "Classification" / "JPEGImages"
SPLIT_TEST = ROOT / "acne04" / "Classification" / "NNEW_test_0.txt"
ANNOTATIONS = ROOT / "acne04v2" / "Acne04-v2_annotations.json"
OUT = ROOT / "acne_yolo"

MAX_SIDE = 1600           # = MAX_SIDE của frontend
JPEG_QUALITY = 92
MIN_BOX = 8               # px trên ảnh đã thu: nốt nhỏ hơn vẫn giữ nhưng ô không nhỏ hơn mức này
VAL_FRACTION = 0.15
SEED = 42
DUP_BITS = 6              # hai ảnh coi là gần trùng khi dHash 16x16 (256 bit) lệch <= 6 bit


def level_of(name: str) -> int:
    return int(name.split("_")[0].removeprefix("levle"))


def dhash(img: Image.Image) -> np.ndarray:
    small = np.asarray(img.convert("L").resize((17, 16), Image.BILINEAR), dtype=np.int16)
    return (small[:, 1:] > small[:, :-1]).flatten()


def main() -> None:
    data = json.loads(ANNOTATIONS.read_text(encoding="utf-8"))
    by_image: dict[int, list] = defaultdict(list)
    for a in data["annotations"]:
        by_image[a["image_id"]].append((a["coordinates"][0], a["coordinates"][1], a["radius"]))
    images = {i["file_name"]: i for i in data["images"]}

    test_names = {line.split()[0] for line in SPLIT_TEST.read_text().splitlines() if line.strip()} & set(images)
    rest = sorted(set(images) - test_names)
    rng = random.Random(SEED)
    split = {n: "test" for n in test_names}
    by_level: dict[int, list[str]] = defaultdict(list)
    for n in rest:
        by_level[level_of(n)].append(n)
    for names in by_level.values():
        rng.shuffle(names)
        n_val = max(1, round(len(names) * VAL_FRACTION))
        for i, n in enumerate(names):
            split[n] = "val" if i < n_val else "train"

    for part in ("train", "val", "test"):
        (OUT / "images" / part).mkdir(parents=True, exist_ok=True)
        (OUT / "labels" / part).mkdir(parents=True, exist_ok=True)

    lesions_out, hashes = {}, {}
    for k, (name, meta) in enumerate(sorted(images.items()), 1):
        part = split[name]
        img = ImageOps.exif_transpose(Image.open(SRC_IMAGES / name)).convert("RGB")
        w0, h0 = img.size
        if (w0, h0) != (meta["width"], meta["height"]):
            raise SystemExit(f"{name}: ảnh {w0}x{h0} khác nhãn {meta['width']}x{meta['height']} (EXIF xoay?)")
        scale = min(1.0, MAX_SIDE / max(w0, h0))
        w, h = round(w0 * scale), round(h0 * scale)
        if scale < 1:
            img = img.resize((w, h), Image.LANCZOS)
        img.save(OUT / "images" / part / name, "JPEG", quality=JPEG_QUALITY)
        hashes[name] = dhash(img)

        lesions, lines = [], []
        for cx, cy, r in by_image[meta["id"]]:
            cx, cy, r = cx * scale, cy * scale, r * scale
            if not (0 <= cx < w and 0 <= cy < h):
                continue
            side = max(2 * r, MIN_BOX)
            x1, y1, x2, y2 = max(0, cx - side / 2), max(0, cy - side / 2), min(w, cx + side / 2), min(h, cy + side / 2)
            lesions.append([round(cx, 1), round(cy, 1), round(r, 1)])
            lines.append(f"0 {(x1 + x2) / 2 / w:.6f} {(y1 + y2) / 2 / h:.6f} {(x2 - x1) / w:.6f} {(y2 - y1) / h:.6f}")
        (OUT / "labels" / part / name).with_suffix(".txt").write_text("\n".join(lines), encoding="utf-8")
        lesions_out[name] = {"split": part, "level": level_of(name), "size": [w, h], "lesions": lesions}
        if k % 200 == 0:
            print(f"  {k}/{len(images)} ảnh", flush=True)

    # Ảnh gần trùng giữa các tập (ACNE04 có những bức bị lặp dưới hai tên, có cặp còn mang hai mức độ khác nhau).
    # Giữ nguyên TEST (để so được với bài báo); loại bản trùng khỏi train / val, và khỏi train nếu trùng với val.
    # KHÔNG bắt được "cùng một người chụp góc khác" — giới hạn của bộ dữ liệu, ghi trong báo cáo.
    names = sorted(hashes)
    matrix = np.stack([hashes[n] for n in names])
    keep_rank = {"test": 0, "val": 1, "train": 2}
    dups, dropped = [], set()
    for i, n in enumerate(names):
        dist = (matrix[i + 1:] != matrix[i]).sum(axis=1)
        for j in np.nonzero(dist <= DUP_BITS)[0]:
            m = names[i + 1 + int(j)]
            if split[n] == split[m]:
                continue
            loser = max((n, m), key=lambda x: keep_rank[split[x]])
            dups.append({"kept": m if loser == n else n, "dropped": loser, "dropped_from": split[loser], "bits": int(dist[j])})
            dropped.add(loser)
    for name in dropped:
        part = split[name]
        (OUT / "images" / part / name).unlink(missing_ok=True)
        (OUT / "labels" / part / name).with_suffix(".txt").unlink(missing_ok=True)
        lesions_out.pop(name, None)

    (OUT / "lesions.json").write_text(json.dumps(lesions_out), encoding="utf-8")
    (OUT / "acne.yaml").write_text(
        f"path: {OUT.resolve().as_posix()}\ntrain: images/train\nval: images/val\ntest: images/test\nnames:\n  0: acne\n",
        encoding="utf-8")
    report = {"max_side": MAX_SIDE, "seed": SEED, "splits": {}, "cross_split_near_duplicates": dups}
    for part in ("train", "val", "test"):
        rows = [v for v in lesions_out.values() if v["split"] == part]
        counts = sorted(len(v["lesions"]) for v in rows)
        radii = [l[2] for v in rows for l in v["lesions"]]
        report["splits"][part] = {
            "images": len(rows), "lesions": sum(counts), "median_lesions_per_image": counts[len(counts) // 2],
            "levels": dict(sorted(Counter(v["level"] for v in rows).items())),
            "median_radius_px": round(float(np.median(radii)), 1)}
    (OUT / "split_report.json").write_text(json.dumps(report, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps(report["splits"], ensure_ascii=False, indent=1))
    print(f"Ảnh trùng giữa các tập: {len(dups)} cặp -> đã loại {len(dropped)} ảnh khỏi train / val")


if __name__ == "__main__":
    main()
