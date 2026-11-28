"""Hiệu chỉnh mức nếp nhăn theo vùng và đo đúng đường chạy của sản phẩm (điểm neo lấy từ MediaPipe, không phải từ FFHQ).

Hơn một phần ba khuôn mặt không có nếp nhăn trán, nên bách phân vị 33 và trung vị trên val của vùng trán đều bằng 0. Vì vậy mọi
vùng dùng chung một luật, chỉ tính trên train / val:
  • hệ số quy đổi = tổng mật độ vẽ tay / tổng mật độ mô hình trên VAL;
  • điểm cắt 1 = bách phân vị 33 của train nếu lớn hơn 0, nếu không thì bách phân vị 10 của các giá trị dương trên train;
    điểm cắt 2 = bách phân vị 67 của train.
Đường chạy sản phẩm: 478 điểm MediaPipe -> `anchors_from_mesh` -> `align` -> mô hình -> mật độ theo vùng, so với mật độ vẽ tay
tính trên chính ảnh FFHQ gốc.

Chạy:  uv run --project backend python ml/skin/calibrate_wrinkle.py --name wrinkle_unet_r34 --model ml/skin/runs/wrinkle_unet_r34/weights/best.onnx
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np
from PIL import Image

from chatbot.skin.regions import validate_landmarks
from chatbot.skin.wrinkles import ZONES, WrinkleSegmenter, align, anchors_from_mesh, densities

DATA = Path(__file__).parent / "data" / "ffhq_wrinkle"
RUNS = Path(__file__).parent / "runs"


def spearman(a, b) -> float:
    def rank(x):
        x = np.asarray(x)
        r = np.empty(len(x))
        r[np.argsort(x, kind="stable")] = np.arange(len(x))
        for v in np.unique(x):
            r[x == v] = r[x == v].mean()
        return r
    ra, rb = rank(a), rank(b)
    return float(np.corrcoef(ra, rb)[0, 1]) if ra.std() > 0 and rb.std() > 0 else 0.0


def agreement(pred: np.ndarray, true: np.ndarray, cuts) -> dict:
    lt, lp = np.digitize(true, cuts), np.digitize(pred, cuts)
    return {"spearman": round(spearman(pred, true), 3), "level_exact": round(float((lt == lp).mean()), 3),
            "low_high_swaps": round(float((np.abs(lt - lp) == 2).mean()), 3),
            "true_level_shares": [round(float((lt == k).mean()), 2) for k in range(3)],
            "confusion_rows_true_cols_pred": [[int(((lt == t) & (lp == p)).sum()) for p in range(3)] for t in range(3)]}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--name", required=True)
    ap.add_argument("--model", required=True)
    args = ap.parse_args()
    split = json.loads((DATA / "split.json").read_text(encoding="utf-8"))
    mesh = json.loads((DATA / "landmarks478.json").read_text(encoding="utf-8"))
    base = json.loads((RUNS / f"eval_{args.name}.json").read_text(encoding="utf-8"))
    threshold = base["threshold_from_val"]
    path = Path(args.model)
    model = WrinkleSegmenter(path.parent, model_file=path.name)

    def pts(i):
        return np.array([split[i][k] for k in ("eye_l", "eye_r", "mouth")], dtype=np.float64)

    def gt(i):
        return np.asarray(Image.open(DATA / "masks" / "manual_wrinkle_masks" / f"{i}.png")) > 127

    ids = {s: sorted(i for i, v in split.items() if v["split"] == s) for s in ("train", "val", "test")}
    train_true = {z: [] for z in ZONES}
    for i in ids["train"]:
        d = densities(gt(i), pts(i))
        for z in ZONES:
            train_true[z].append(d[z])
    train_true = {z: np.array(v) for z, v in train_true.items()}

    val_true, val_pred = {z: [] for z in ZONES}, {z: [] for z in ZONES}
    for i in ids["val"]:
        img = Image.open(DATA / "images" / f"{i}.png").convert("RGB")
        dp, dt = densities(model.predict(img) > threshold, pts(i)), densities(gt(i), pts(i))
        for z in ZONES:
            val_pred[z].append(dp[z])
            val_true[z].append(dt[z])

    cuts, scale = {}, {}
    for z in ZONES:
        p33, p67 = np.percentile(train_true[z], [33, 67])
        positive = train_true[z][train_true[z] > 0]
        cuts[z] = [round(float(p33 if p33 > 0 else np.percentile(positive, 10)), 5), round(float(p67), 5)]
        scale[z] = round(float(np.sum(val_true[z]) / max(np.sum(val_pred[z]), 1e-9)), 3)

    rows = base["test_per_image"]
    test_true = {z: np.array([r[f"gt_{z}"] for r in rows]) for z in ZONES}
    test_pred = {z: np.array([r[f"pred_{z}"] for r in rows]) for z in ZONES}

    # Đường chạy sản phẩm trên test: căn mặt bằng điểm neo MediaPipe
    product = {z: [] for z in ZONES}
    for r in rows:
        img = Image.open(DATA / "images" / f"{r['id']}.png").convert("RGB")
        anchors = anchors_from_mesh(validate_landmarks(mesh[r["id"]]), *img.size)
        aligned, new_pts = align(img, *anchors)
        d = densities(model.predict(aligned) > threshold, new_pts)
        for z in ZONES:
            product[z].append(d[z])
    product = {z: np.array(v) for z, v in product.items()}

    out = {"threshold": threshold, "cuts": cuts, "scale": scale,
           "train_gt_share_zero": {z: round(float((train_true[z] == 0).mean()), 3) for z in ZONES},
           "train_gt_percentiles_10_33_50_67_90": {z: [round(float(v), 5) for v in np.percentile(train_true[z], [10, 33, 50, 67, 90])]
                                                   for z in ZONES},
           "val": {z: agreement(np.array(val_pred[z]) * scale[z], np.array(val_true[z]), cuts[z]) for z in ZONES},
           "test_ffhq_anchors": {z: agreement(test_pred[z] * scale[z], test_true[z], cuts[z]) for z in ZONES},
           "test_product_path_mediapipe_anchors": {z: agreement(product[z] * scale[z], test_true[z], cuts[z]) for z in ZONES}}
    (RUNS / f"calibration_{args.name}.json").write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    for k, v in out.items():
        if isinstance(v, dict) and all(isinstance(x, dict) for x in v.values()):
            print("==", k)
            for z, r in v.items():
                print("   ", z, r)
        else:
            print(k, v)


if __name__ == "__main__":
    main()
