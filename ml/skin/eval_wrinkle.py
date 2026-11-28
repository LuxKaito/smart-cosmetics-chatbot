"""Đo mô hình nếp nhăn qua ĐÚNG lớp của API (`chatbot.skin.wrinkles`): khoanh vùng theo điểm ảnh VÀ mức theo vùng mặt.

Quy trình (mọi lựa chọn làm trên train / val, test chỉ để báo cáo):
  1. Ngưỡng xác suất = ngưỡng cho F1 điểm ảnh cao nhất trên VAL.
  2. Mật độ nếp nhăn mỗi vùng (trán / quanh mắt / quanh miệng) = tỉ lệ điểm ảnh nếp nhăn trong vùng.
  3. Hai điểm cắt ít / vừa / nhiều của mỗi vùng = bách phân vị 33 % và 67 % của mật độ VẼ TAY trên TRAIN.
  4. Hệ số quy đổi mật độ mô hình -> mật độ vẽ tay của mỗi vùng = trung vị(vẽ tay) / trung vị(mô hình) trên VAL.
  5. Báo cáo trên TEST: F1 / JSI điểm ảnh (gộp cả tập, kèm F1 "cho lệch 3 px"), tương quan hạng Spearman, tỉ lệ đúng mức,
     tỉ lệ nhầm ít <-> nhiều; lặp lại với ảnh bị làm xấu giống ảnh điện thoại (thu còn 60 % rồi phóng lại, JPEG 85) và với
     ảnh đi qua hàm căn mặt `align()` của API.

Chạy:  uv run --project backend python ml/skin/eval_wrinkle.py --name wrinkle_unet_r34 --model ml/skin/runs/wrinkle_unet_r34/weights/best.onnx
"""
from __future__ import annotations

import argparse
import io
import json
import time
from pathlib import Path

import numpy as np
from PIL import Image, ImageFilter

from chatbot.skin.wrinkles import ZONES, WrinkleSegmenter, align, densities

DATA = Path(__file__).parent / "data" / "ffhq_wrinkle"
RUNS = Path(__file__).parent / "runs"
SWEEP = [round(t, 2) for t in np.arange(0.1, 0.91, 0.05)]
TOLERANCE = 3                                               # px, cho F1 "cho lệch"


def points(row: dict) -> np.ndarray:
    return np.array([row["eye_l"], row["eye_r"], row["mouth"]], dtype=np.float64)


def gt_mask(image_id: str) -> np.ndarray:
    return np.asarray(Image.open(DATA / "masks" / "manual_wrinkle_masks" / f"{image_id}.png")) > 127


def degrade(img: Image.Image) -> Image.Image:
    small = img.resize((round(img.width * 0.6), round(img.height * 0.6)), Image.BOX).resize(img.size, Image.BILINEAR)
    buf = io.BytesIO()
    small.save(buf, "JPEG", quality=85)
    return Image.open(io.BytesIO(buf.getvalue())).convert("RGB")


def dilate(mask: np.ndarray, r: int) -> np.ndarray:
    return np.asarray(Image.fromarray(mask.astype(np.uint8) * 255).filter(ImageFilter.MaxFilter(2 * r + 1))) > 127


def spearman(a: np.ndarray, b: np.ndarray) -> float:
    def rank(x):
        order = np.argsort(x, kind="stable")
        r = np.empty(len(x))
        r[order] = np.arange(len(x))
        for v in np.unique(x):                              # hạng trung bình cho các giá trị bằng nhau
            r[x == v] = r[x == v].mean()
        return r
    ra, rb = rank(np.asarray(a)), rank(np.asarray(b))
    return float(np.corrcoef(ra, rb)[0, 1]) if ra.std() > 0 and rb.std() > 0 else 0.0


def run(model: WrinkleSegmenter, split: dict, ids: list[str], mode: str) -> tuple[list[np.ndarray], list[np.ndarray], list[np.ndarray], float]:
    """Trả (xác suất, mặt nạ vẽ tay, điểm mốc) của từng ảnh theo chế độ: clean | phone | aligned."""
    probs, masks, marks, started = [], [], [], time.perf_counter()
    for i in ids:
        img, mask, pts = Image.open(DATA / "images" / f"{i}.png").convert("RGB"), gt_mask(i), points(split[i])
        if mode == "phone":
            img = degrade(img)
        elif mode == "aligned":                             # đi qua hàm căn mặt của API; mặt nạ được căn theo cùng phép biến đổi
            mask_img = Image.fromarray(mask.astype(np.uint8) * 255)
            img, new_pts = align(img, *pts)
            mask = np.asarray(align(mask_img, *pts)[0]) > 127
            pts = new_pts
        probs.append(model.predict(img).astype(np.float16))
        masks.append(mask)
        marks.append(pts)
    return probs, masks, marks, (time.perf_counter() - started) / max(len(ids), 1)


def pixel_scores(probs, masks, threshold: float, tolerant: bool = False) -> dict:
    tp = fp = fn = 0
    tp_p = n_p = tp_r = n_r = 0
    for p, m in zip(probs, masks, strict=True):
        pred = p > threshold
        tp += int((pred & m).sum())
        fp += int((pred & ~m).sum())
        fn += int((~pred & m).sum())
        if tolerant:
            tp_p += int((pred & dilate(m, TOLERANCE)).sum())
            n_p += int(pred.sum())
            tp_r += int((m & dilate(pred, TOLERANCE)).sum())
            n_r += int(m.sum())
    out = {"threshold": threshold, "precision": round(tp / max(tp + fp, 1), 4), "recall": round(tp / max(tp + fn, 1), 4),
           "f1": round(2 * tp / max(2 * tp + fp + fn, 1), 4), "jsi": round(tp / max(tp + fp + fn, 1), 4)}
    if tolerant:
        pr, rc = tp_p / max(n_p, 1), tp_r / max(n_r, 1)
        out[f"f1_within_{TOLERANCE}px"] = round(2 * pr * rc / max(pr + rc, 1e-9), 4)
    return out


def zone_table(probs, masks, marks, threshold: float) -> tuple[dict, dict]:
    pred = {z: [] for z in ZONES}
    true = {z: [] for z in ZONES}
    for p, m, pts in zip(probs, masks, marks, strict=True):
        dp, dt = densities(p > threshold, pts), densities(m, pts)
        for z in ZONES:
            pred[z].append(dp[z])
            true[z].append(dt[z])
    return {z: np.array(v) for z, v in pred.items()}, {z: np.array(v) for z, v in true.items()}


def zone_report(pred: dict, true: dict, cuts: dict, scale: dict) -> dict:
    out = {}
    for z in ZONES:
        lv_true, lv_pred = np.digitize(true[z], cuts[z]), np.digitize(pred[z] * scale[z], cuts[z])
        out[z] = {"spearman": round(spearman(pred[z], true[z]), 3), "level_exact": round(float((lv_true == lv_pred).mean()), 3),
                  "low_high_swaps": round(float((np.abs(lv_true - lv_pred) == 2).mean()), 3),
                  "confusion_rows_true_cols_pred": [[int(((lv_true == t) & (lv_pred == p)).sum()) for p in range(3)] for t in range(3)]}
    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--name", required=True)
    ap.add_argument("--model", required=True)
    ap.add_argument("--limit", type=int, default=0, help="chỉ đo N ảnh mỗi tập (thử nhanh)")
    args = ap.parse_args()

    split = json.loads((DATA / "split.json").read_text(encoding="utf-8"))
    ids = {s: sorted(i for i, v in split.items() if v["split"] == s)[: args.limit or None] for s in ("train", "val", "test")}
    path = Path(args.model)
    model = WrinkleSegmenter(path.parent, model_file=path.name)

    # 1. ngưỡng trên val
    v_probs, v_masks, v_marks, _ = run(model, split, ids["val"], "clean")
    sweep = [pixel_scores(v_probs, v_masks, t) for t in SWEEP]
    threshold = max(sweep, key=lambda r: r["f1"])["threshold"]
    # 3. điểm cắt mức từ mật độ vẽ tay trên train
    train_true = {z: [] for z in ZONES}
    for i in ids["train"]:
        d = densities(gt_mask(i), points(split[i]))
        for z in ZONES:
            train_true[z].append(d[z])
    cuts = {z: [round(float(c), 5) for c in np.percentile(train_true[z], [33, 67])] for z in ZONES}
    # 4. hệ số quy đổi trên val
    v_pred, v_true = zone_table(v_probs, v_masks, v_marks, threshold)
    scale = {z: round(float(np.median(v_true[z]) / max(np.median(v_pred[z]), 1e-6)), 3) for z in ZONES}
    del v_probs, v_masks

    result = {"name": args.name, "model": str(path), "threshold_from_val": threshold, "val_sweep": sweep,
              "level_cuts_from_train_gt": cuts, "pred_to_gt_scale_from_val": scale,
              "val": {"pixel": max(sweep, key=lambda r: r["f1"]), "zones": zone_report(v_pred, v_true, cuts, scale)}}
    for mode in ("clean", "phone", "aligned"):
        probs, masks, marks, seconds = run(model, split, ids["test"], mode)
        pred, true = zone_table(probs, masks, marks, threshold)
        result[f"test_{mode}"] = {"images": len(ids["test"]), "seconds_per_image_cpu": round(seconds, 2),
                                  "pixel": pixel_scores(probs, masks, threshold, tolerant=True),
                                  "zones": zone_report(pred, true, cuts, scale)}
        if mode == "clean":
            result["test_per_image"] = [{"id": i, **{f"gt_{z}": float(true[z][k]) for z in ZONES},
                                         **{f"pred_{z}": float(pred[z][k]) for z in ZONES}} for k, i in enumerate(ids["test"])]
    RUNS.mkdir(parents=True, exist_ok=True)
    out = RUNS / f"eval_{args.name}.json"
    out.write_text(json.dumps(result, ensure_ascii=False, indent=1), encoding="utf-8")
    result.pop("test_per_image")
    result.pop("val_sweep")
    print(json.dumps(result, ensure_ascii=False, indent=1))
    print(f"-> {out}")


if __name__ == "__main__":
    main()
