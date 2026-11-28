"""Đo mô hình phát hiện từng loại tổn thương mụn trên CẢ khuôn mặt, qua đúng lớp `AcneDetector` của API (letterbox, chia ô,
NMS), rồi chấm mức độ theo QĐ 75/QĐ-BYT (`chatbot.skin.classify.byt_level`) và so với mức tính từ nhãn bác sĩ.

- Ảnh val / test của `prepare_acne_types.py` (theo `split.json`), thu về cạnh dài 2560 px như lúc chuẩn bị.
- Khớp theo tâm: một khung dự đoán đúng khi tâm nằm trong một khung nhãn CÙNG loại chưa được ghép.
- Ngưỡng tin cậy chọn trên VAL: mức QĐ 75 đúng nhiều nhất trong các ngưỡng KHÔNG chấm nhẹ hơn bác sĩ (hoặc chấm nhẹ ít nhất)
  — bỏ sót mụn cần điều trị nguy hại hơn báo dư; TEST chỉ để báo cáo.
Chạy (từ gốc repo): uv run --project backend python ml/skin/eval_acne_types.py <tệp onnx>
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

import numpy as np
from PIL import Image

HERE = Path(__file__).parent
DATA = HERE / "data" / "acne_types"
SRC = HERE / "data" / "roboflow" / "detect-4fwbi__acnescu__v1" / "train"
ACNE_KINDS = ("closed_comedo", "open_comedo", "papule", "pustule", "nodule")
CONFS = (0.05, 0.08, 0.1, 0.12, 0.15, 0.2, 0.25, 0.3)
ORDER = ("không thấy rõ", "nhẹ", "vừa", "nặng")


def load(part: str, names: list[str]) -> list[tuple[str, Image.Image, list]]:
    sys.path.insert(0, str(HERE))
    from prepare_acne_types import LONG_SIDE, read_boxes

    ids = json.loads((DATA / "split.json").read_text())["parts"][part]
    files = {int(re.match(r"(\d+)_jpg", p.name).group(1)): p for p in (SRC / "images").glob("*.jpg")}
    out = []
    for i in ids:
        img = Image.open(files[i]).convert("RGB")
        s = LONG_SIDE / max(img.size)
        img = img.resize((round(img.width * s), round(img.height * s)), Image.LANCZOS)
        W, H = img.size
        gt = [(names[c], x1 * W, y1 * H, x2 * W, y2 * H) for c, x1, y1, x2, y2 in read_boxes(SRC / "labels" / (files[i].stem + ".txt"))]
        out.append((f"scu{i}", img, gt))
    return out


def match(preds, gt, kind):
    p = [b for b in preds if b[0] == kind]
    g = [b for b in gt if b[0] == kind]
    used = set()
    tp = 0
    for _, x1, y1, x2, y2, _s in sorted(p, key=lambda b: -b[5]):
        cx, cy = (x1 + x2) / 2, (y1 + y2) / 2
        for j, (_, gx1, gy1, gx2, gy2) in enumerate(g):
            if j not in used and gx1 <= cx <= gx2 and gy1 <= cy <= gy2:
                used.add(j)
                tp += 1
                break
    return tp, len(p), len(g)


def evaluate(images, raw, names, conf):
    from chatbot.skin.classify import byt_level

    per = {k: [0, 0, 0] for k in names}
    levels = []

    def count(boxes) -> dict[str, int]:
        return {k: sum(1 for b in boxes if b[0] == k) for k in names}

    for (_name, _img, gt), dets in zip(images, raw, strict=True):
        preds = [(names[c], x1, y1, x2, y2, s) for x1, y1, x2, y2, s, c in dets if s >= conf]
        for k in names:
            tp, np_, ng = match(preds, gt, k)
            per[k][0] += tp
            per[k][1] += np_
            per[k][2] += ng
        levels.append((byt_level(count(gt)), byt_level(count(preds))))
    stats = {}
    for k, (tp, np_, ng) in per.items():
        p = tp / np_ if np_ else 0.0
        r = tp / ng if ng else 0.0
        stats[k] = {"precision": round(p, 3), "recall": round(r, 3), "f1": round(2 * p * r / (p + r), 3) if p + r else 0.0,
                    "gt": ng, "pred": np_}
    exact = np.mean([a == b for a, b in levels])
    under = np.mean([ORDER.index(b) < ORDER.index(a) for a, b in levels])
    within = np.mean([abs(ORDER.index(a) - ORDER.index(b)) <= 1 for a, b in levels])
    return stats, {"exact": round(float(exact), 3), "under": round(float(under), 3), "within_one": round(float(within), 3),
                   "pairs": levels}


def main() -> None:
    from chatbot.skin.models import AcneDetector

    onnx = Path(sys.argv[1])
    det = AcneDetector(onnx.parent, onnx.name)
    names = det.names
    result = {}
    for part in ("val", "test"):
        images = load(part, names)
        raw = [det.detect(img, conf=min(CONFS)) for _, img, _ in images]
        result[part] = {conf: evaluate(images, raw, names, conf) for conf in CONFS}
    def macro(stats) -> float:
        return float(np.mean([stats[k]["f1"] for k in ACNE_KINDS]))

    best = max(CONFS, key=lambda c: (-result["val"][c][1]["under"], result["val"][c][1]["exact"]))
    val = result["val"][best]
    print(f"ngưỡng chọn trên val: {best} (mức QĐ 75 đúng {val[1]['exact']:.0%}, chấm nhẹ hơn {val[1]['under']:.0%}, "
          f"F1 trung bình các lớp mụn {macro(val[0]):.3f})")
    stats, levels = result["test"][best]
    for k, v in stats.items():
        print(f"  {k:18s} P {v['precision']:.2f}  R {v['recall']:.2f}  F1 {v['f1']:.2f}  (nhãn {v['gt']}, dự đoán {v['pred']})")
    print(f"mức độ QĐ 75 trên test ({len(levels['pairs'])} ảnh): đúng {levels['exact']:.0%}, lệch <= 1 mức {levels['within_one']:.0%}, "
          f"chấm NHẸ hơn bác sĩ {levels['under']:.0%}")
    out = HERE / "runs" / f"eval_{onnx.stem}.json"
    out.write_text(json.dumps({"conf": best, "test": {"classes": stats, "levels": levels},
                               "val": {str(c): {"classes": result["val"][c][0],
                                                "levels": {k: v for k, v in result["val"][c][1].items() if k != "pairs"}}
                                       for c in CONFS}}, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"-> {out}")


if __name__ == "__main__":
    main()
