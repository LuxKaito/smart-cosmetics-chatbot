"""Mô hình mụn còn thấy được bao nhiêu khi ảnh ÍT chi tiết hơn: thu nhỏ ảnh test ACNE04 theo nhiều tỉ lệ rồi đo lại.

Dùng để đặt ngưỡng "ảnh đủ chi tiết để đếm mụn" cho Phân tích da. Ảnh khung hình camera điện thoại thường có khuôn mặt rộng
chỉ ~400 điểm ảnh, trong khi ảnh ACNE04 chụp cận (ảnh rộng ~1440 px, thường chỉ nửa khuôn mặt).

Thước đo chung giữa hai loại ảnh: BÁN KÍNH TRUNG VỊ CỦA NỐT MỤN (px) trong ảnh — ACNE04 có nhãn bán kính; ảnh khách thì ước
lượng từ bề rộng khuôn mặt (xem README). Mỗi tỉ lệ: thu nhỏ ảnh (LANCZOS), chạy ĐÚNG `AcneDetector.detect()` của API, khớp
nốt bằng `eval_acne.match` (toạ độ nhãn nhân theo tỉ lệ), ở ngưỡng đang dùng.

Chạy:  uv run --project backend python ml/skin/acne_resolution.py [--limit 120]
Kết quả: ml/skin/runs/acne_resolution.json
"""
from __future__ import annotations

import argparse
import json

import numpy as np
from eval_acne import DATA, RUNS, match
from PIL import Image, ImageFilter

from chatbot.skin.models import CONF, get_detector

SCALES = (1.0, 0.7, 0.5, 0.35, 0.25, 0.18, 0.13)
# Thêm: làm mịn như khung hình video điện thoại (giảm nhiễu) ở tỉ lệ ~ảnh khách (mặt ~400 px), bán kính Gauss theo px của ảnh đã thu nhỏ
SMOOTHED = ((0.5, 0.8), (0.5, 1.5), (0.35, 0.8), (0.35, 1.5))


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--limit", type=int, default=0, help="chỉ đo N ảnh test đầu tiên")
    ap.add_argument("--smoothed", action="store_true", help="chỉ đo các trường hợp đã làm mịn (SMOOTHED)")
    args = ap.parse_args()
    labels = json.loads((DATA / "lesions.json").read_text(encoding="utf-8"))
    names = sorted(n for n, v in labels.items() if v["split"] == "test" and v["lesions"])
    if args.limit:
        names = names[: args.limit]
    det = get_detector()
    radius = np.median([les[2] for n in names for les in labels[n]["lesions"]])
    out = {"images": len(names), "conf": CONF, "median_lesion_radius_px_at_scale_1": round(float(radius), 2), "scales": []}
    cases = [(sc, 0.0) for sc in SCALES] if not args.smoothed else list(SMOOTHED)
    for s, blur in cases:
        tp = fp = gt = 0
        for n in names:
            img = Image.open(DATA / "images" / "test" / n).convert("RGB")
            if s != 1.0:
                img = img.resize((max(1, round(img.width * s)), max(1, round(img.height * s))), Image.LANCZOS)
            if blur:
                img = img.filter(ImageFilter.GaussianBlur(blur))
            lesions = [[x * s, y * s, r * s] for x, y, r in labels[n]["lesions"]]
            preds = sorted(det.detect(img), key=lambda p: -p[4])
            hits = match(preds, lesions)
            tp += sum(hits)
            fp += len(hits) - sum(hits)
            gt += len(lesions)
        row = {"scale": s, "blur": blur, "median_lesion_radius_px": round(float(radius * s), 2), "recall": round(tp / max(gt, 1), 3),
               "precision": round(tp / max(tp + fp, 1), 3), "found_per_true": round((tp + fp) / max(gt, 1), 3)}
        out["scales"].append(row)
        print(row, flush=True)
    RUNS.mkdir(exist_ok=True)
    (RUNS / ("acne_resolution_smoothed.json" if args.smoothed else "acne_resolution.json")).write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")


if __name__ == "__main__":
    main()
