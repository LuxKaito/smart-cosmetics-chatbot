"""Tập học bản 2 của mô hình mụn: AcneSCU (nhãn bác sĩ, 7 lớp) + ACNE04 (ảnh chụp bằng máy ảnh thường, nhãn Acne04-v2).

Acne04-v2 (Gazeau et al., MICCAI 2024) chỉ có một lớp "acne" (tâm + bán kính), nên loại tổn thương của từng nốt lấy từ mô hình
hiện tại (nhãn giả):
- dự đoán MỤN (nhân mụn, sẩn, mủ, nang) có tâm trong vòng tròn của chuyên gia, điểm cao nhất -> lấy loại và khung của dự đoán
  (khung mô hình chặt hơn vòng tròn); không có -> `papule` với khung ngoại tiếp vòng tròn (chuyên gia ACNE04 đếm chủ yếu nốt viêm);
- tổn thương MỤN mô hình thấy chắc (điểm >= PSEUDO_SURE) ở ngoài mọi vòng tròn được thêm vào: chuyên gia ACNE04 không đếm nhân
  mụn, và ở ảnh nặng chỉ khoanh một phần số nốt viêm đang thấy rõ — bỏ chúng thì mô hình học rằng các nốt đó là nền;
- KHÔNG thêm nhãn giả sẹo (mô hình hiện tại hay gọi cụm mụn đỏ là sẹo).

Không rò rỉ sang tập đo: loại ảnh của `test_100` / `dev_100` theo tên VÀ ảnh gần trùng (dHash); 12 ảnh mức 3 trong
`test_release_to_train.json` được chuyển từ test sang học (tập học gần như không có ảnh rất nặng). Ảnh to đưa về cạnh dài 2560 rồi
cắt ô 1280 bước 960 như `prepare_acne_types.py`; ảnh nhỏ giữ nguyên cỡ. Số ô ACNE04 không vượt số ô AcneSCU để nhãn bác sĩ không
bị lấn.

Chạy (GPU, venv huấn luyện):  ml/skin/.venv/Scripts/python.exe ml/skin/prepare_acne04_types.py
Ra:  ml/skin/data/acne_mix/{train,val}/{images,labels} + acne_mix.yaml + report.json
     ml/skin/runs/acne_mix_pseudo_preview/*.jpg   (ảnh nặng có nhãn giả, để xem bằng mắt)
"""
from __future__ import annotations

import json
import random
import shutil
from collections import Counter, defaultdict
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

HERE = Path(__file__).parent
DATA = HERE / "data"
JPG = DATA / "acne04" / "Classification" / "JPEGImages"
V2 = DATA / "acne04v2" / "Acne04-v2_annotations.json"
SCU = DATA / "acne_types"
OUT = DATA / "acne_mix"
PREVIEW = HERE / "runs" / "acne_mix_pseudo_preview"
MODEL = HERE / "runs" / "acne_types_y11n_1280" / "weights" / "best.pt"
CLASSES = ["closed_comedo", "open_comedo", "papule", "pustule", "nodule", "atrophic_scar", "hypertrophic_scar"]
ACNE = {0, 1, 2, 3, 4}
COMEDO = {0, 1}
PAPULE = 2
LONG_SIDE, TILE, STRIDE, MIN_BIG = 2560, 1280, 960, 2000
PSEUDO_SURE, PRED_CONF = 0.40, 0.05
DUP_BITS, VAL_FRACTION, SEED = 20, 0.10, 42
MAX_UNMATCHED = 0.60


def dhash(path: Path) -> np.ndarray:
    g = np.asarray(Image.open(path).convert("L").resize((17, 16), Image.LANCZOS), dtype=np.int16)
    return (g[:, 1:] > g[:, :-1]).flatten()


def tiles(width: int, height: int) -> list[tuple[int, int]]:
    def starts(size: int) -> list[int]:
        if size <= TILE:
            return [0]
        s = list(range(0, size - TILE + 1, STRIDE))
        return s if s[-1] == size - TILE else [*s, size - TILE]
    return [(x, y) for y in starts(height) for x in starts(width)]


def pool_and_split() -> tuple[dict[str, str], dict]:
    held_test = set(json.loads((DATA / "acne04" / "test_100.json").read_text(encoding="utf-8")))
    held_dev = set(json.loads((DATA / "acne04" / "dev_100.json").read_text(encoding="utf-8")))
    released = set(json.loads((DATA / "acne04" / "test_release_to_train.json").read_text(encoding="utf-8")))
    held = (held_test - released) | held_dev
    v2 = json.loads(V2.read_text(encoding="utf-8"))
    names = sorted(im["file_name"] for im in v2["images"])
    held_hashes = [dhash(JPG / n) for n in sorted(held)]
    own = {n: dhash(JPG / n) for n in names if n not in held}
    dups = [n for n, h0 in own.items() if any(int((h0 != h).sum()) <= DUP_BITS for h in held_hashes)]
    pool = [n for n in names if n not in held and n not in dups]
    assert not set(pool) & held, "ảnh tập đo lọt vào tập học"
    by_level = defaultdict(list)
    for n in pool:
        by_level[n.split("_")[0]].append(n)
    rng = random.Random(SEED)
    split = {}
    for _level, items in sorted(by_level.items()):
        rng.shuffle(items)
        k = max(1, round(len(items) * VAL_FRACTION))
        split.update({n: "val" for n in items[:k]})
        split.update({n: "train" for n in items[k:]})
    return split, {"pool": len(pool), "near_duplicates_dropped": dups, "released_from_test": sorted(released)}


def main() -> None:
    from ultralytics import YOLO

    split, info = pool_and_split()
    v2 = json.loads(V2.read_text(encoding="utf-8"))
    circles: dict[str, list] = defaultdict(list)
    files = {im["id"]: im["file_name"] for im in v2["images"]}
    for a in v2["annotations"]:
        circles[files[a["image_id"]]].append((a["coordinates"][0], a["coordinates"][1], a["radius"]))

    model = YOLO(str(MODEL))
    shutil.rmtree(OUT, ignore_errors=True)
    shutil.rmtree(PREVIEW, ignore_errors=True)
    PREVIEW.mkdir(parents=True)
    for part in ("train", "val"):
        (OUT / part / "images").mkdir(parents=True)
        (OUT / part / "labels").mkdir(parents=True)
        (OUT / "_pool" / part).mkdir(parents=True)

    stats = Counter()
    per_class = Counter()
    acne04_tiles: dict[str, list[str]] = {"train": [], "val": []}
    previews = 0
    for name, part in sorted(split.items()):
        img = Image.open(JPG / name).convert("RGB")
        W, H = img.size
        scale = LONG_SIDE / max(W, H) if max(W, H) >= MIN_BIG else 1.0
        if scale != 1.0:
            img = img.resize((round(W * scale), round(H * scale)), Image.LANCZOS)
        W, H = img.size
        cs = [(x * scale, y * scale, r * scale) for x, y, r in circles[name]]
        offsets = tiles(W, H) if max(W, H) > TILE else [(0, 0)]
        for ox, oy in offsets:
            tw, th = (TILE, TILE) if max(W, H) > TILE else (W, H)
            crop = img.crop((ox, oy, ox + tw, oy + th))
            res = model.predict(crop, imgsz=TILE, conf=PRED_CONF, iou=0.45, max_det=500, verbose=False)[0]
            preds = [(*b, float(s), int(c)) for b, s, c in zip(res.boxes.xyxy.tolist(), res.boxes.conf.tolist(),
                                                              res.boxes.cls.tolist(), strict=True)]
            local = [(x - ox, y - oy, r) for x, y, r in cs if ox <= x < ox + tw and oy <= y < oy + th]
            boxes = []
            for x, y, r in local:
                inside = [p for p in preds if p[5] in ACNE and np.hypot((p[0] + p[2]) / 2 - x, (p[1] + p[3]) / 2 - y) <= r]
                if inside:
                    best = max(inside, key=lambda p: p[4])
                    side = max(best[2] - best[0], best[3] - best[1])
                    if side <= 4 * r:
                        boxes.append((best[5], *best[:4]))
                        stats["matched"] += 1
                        continue
                boxes.append((PAPULE, x - r, y - r, x + r, y + r))
                stats["unmatched"] += 1
            for p in preds:
                if p[5] in ACNE and p[4] >= PSEUDO_SURE:
                    cx, cy = (p[0] + p[2]) / 2, (p[1] + p[3]) / 2
                    if all(np.hypot(cx - x, cy - y) > r for x, y, r in local):
                        boxes.append((p[5], *p[:4]))
                        stats["pseudo_outside_expert"] += 1
            if not boxes:
                continue
            lines = []
            for c, x1, y1, x2, y2 in boxes:
                x1, y1, x2, y2 = max(x1, 0), max(y1, 0), min(x2, tw), min(y2, th)
                if x2 - x1 < 2 or y2 - y1 < 2:
                    continue
                lines.append(f"{c} {(x1 + x2) / 2 / tw:.6f} {(y1 + y2) / 2 / th:.6f} {(x2 - x1) / tw:.6f} {(y2 - y1) / th:.6f}")
                per_class[CLASSES[c]] += 1
            stem = f"a04_{Path(name).stem}_{ox}_{oy}"
            crop.save(OUT / "_pool" / part / f"{stem}.jpg", quality=92)            # ghi ngay: giữ hàng nghìn ô trong RAM sẽ tràn
            (OUT / "_pool" / part / f"{stem}.txt").write_text("\n".join(lines))
            acne04_tiles[part].append(stem)
            if previews < 30 and name.split("_")[0] in ("levle2", "levle3") and len(boxes) >= 15:
                view = crop.copy()
                d = ImageDraw.Draw(view)
                for x, y, r in local:
                    d.ellipse([x - r, y - r, x + r, y + r], outline=(255, 255, 255), width=2)
                for c, x1, y1, x2, y2 in boxes:
                    d.rectangle([x1, y1, x2, y2], outline=("#F5C400" if c in COMEDO else "#FF2D6F" if c in (2, 3) else "#9B5CFF"), width=3)
                view.save(PREVIEW / f"{Path(name).stem}_{ox}_{oy}.jpg", quality=85)
                previews += 1

    unmatched = stats["unmatched"] / max(stats["matched"] + stats["unmatched"], 1)
    scu_counts = {p: len(list((SCU / p / "images").glob("*.jpg"))) for p in ("train", "val")}
    rng = random.Random(SEED)
    for part in ("train", "val"):
        chosen = acne04_tiles[part]
        if len(chosen) > scu_counts[part]:
            chosen = rng.sample(chosen, scu_counts[part])
        for stem in chosen:
            shutil.move(OUT / "_pool" / part / f"{stem}.jpg", OUT / part / "images" / f"{stem}.jpg")
            shutil.move(OUT / "_pool" / part / f"{stem}.txt", OUT / part / "labels" / f"{stem}.txt")
        for f in (SCU / part / "images").glob("*.jpg"):
            shutil.copy(f, OUT / part / "images" / f.name)
            shutil.copy(SCU / part / "labels" / f"{f.stem}.txt", OUT / part / "labels" / f"{f.stem}.txt")
        info[f"{part}_tiles"] = {"acne04": len(chosen), "acne04_before_cap": len(acne04_tiles[part]), "acnescu": scu_counts[part]}
    shutil.rmtree(OUT / "_pool", ignore_errors=True)
    (OUT / "acne_mix.yaml").write_text(
        f"path: {OUT.as_posix()}\ntrain: train/images\nval: val/images\nnames:\n"
        + "".join(f"  {i}: {c}\n" for i, c in enumerate(CLASSES)), encoding="utf-8")
    info.update({"expert_lesions_matched": stats["matched"], "expert_lesions_defaulted_to_papule": stats["unmatched"],
                 "defaulted_fraction": round(unmatched, 3), "pseudo_labels_outside_expert": stats["pseudo_outside_expert"],
                 "acne04_labels_per_class": dict(per_class)})
    (OUT / "report.json").write_text(json.dumps(info, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps({k: v for k, v in info.items() if k != "near_duplicates_dropped"}, ensure_ascii=False, indent=1))
    if unmatched > MAX_UNMATCHED:
        raise SystemExit(f"Tỉ lệ nốt chuyên gia không khớp loại {unmatched:.0%} > {MAX_UNMATCHED:.0%}: xem lại cách gán nhãn giả.")


if __name__ == "__main__":
    main()
