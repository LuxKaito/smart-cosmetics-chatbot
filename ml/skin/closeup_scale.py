"""Ảnh cận da: có nên phóng to gấp đôi trước khi đưa vào mô hình mụn không?

Dựng ảnh cận từ ảnh AcneSCU có nhãn bác sĩ (cắt má trái, má phải, trán ở cỡ gần với ảnh cận khách gửi), ở hai tình trạng: nét
như ảnh gốc và làm mịn như ảnh điện thoại. So cách đang dùng (một lượt) với cách phóng x2 (mô hình xem thêm bốn ô ở tỉ lệ lớn
hơn): precision / recall theo từng loại (khớp theo tâm như `eval_acne_types.py`) và mức QĐ 75 so với mức tính từ nhãn.

Chạy (từ gốc repo):  uv run --project backend python ml/skin/closeup_scale.py val
"""
from __future__ import annotations

import io
import sys

from eval_acne_types import ACNE_KINDS, ORDER, load, match
from PIL import Image

from chatbot.skin.classify import SCARS, byt_level
from chatbot.skin.models import CONF, get_detector

CROPS = {"má trái": (0.30, 0.56, 1200, 1600), "má phải": (0.70, 0.56, 1200, 1600), "trán": (0.50, 0.24, 1600, 1200)}   # tâm x, tâm y, rộng, cao


def phone(img: Image.Image) -> Image.Image:
    """Làm mịn như ảnh điện thoại: thu còn 60 % rồi phóng lại, nén JPEG 85."""
    soft = img.resize((round(img.width * 0.6), round(img.height * 0.6)), Image.BILINEAR).resize(img.size, Image.BICUBIC)
    buf = io.BytesIO()
    soft.save(buf, "JPEG", quality=85)
    return Image.open(io.BytesIO(buf.getvalue())).convert("RGB")


def main(part: str) -> None:
    det = get_detector()
    names = det.names

    def doubled(img: Image.Image) -> list[tuple]:
        big = img.resize((img.width * 2, img.height * 2), Image.LANCZOS)
        return [(x1 / 2, y1 / 2, x2 / 2, y2 / 2, s, c) for x1, y1, x2, y2, s, c in det.detect(big)]

    methods = {"một lượt (đang dùng)": det.detect, "phóng x2": doubled}
    stats = {(cond, m): {"by": {k: [0, 0, 0] for k in ACNE_KINDS}, "levels": [], "scars": [0, 0]}
             for cond in ("nét", "mịn như điện thoại") for m in methods}
    images = load(part, names)
    crops = 0
    for _name, img, gt in images:
        W, H = img.size
        for cx, cy, w, h in CROPS.values():
            x0, y0 = max(0, min(W - w, round(cx * W - w / 2))), max(0, min(H - h, round(cy * H - h / 2)))
            crop = img.crop((x0, y0, x0 + w, y0 + h))
            inside = [(k, x1 - x0, y1 - y0, x2 - x0, y2 - y0) for k, x1, y1, x2, y2 in gt
                      if x0 <= (x1 + x2) / 2 < x0 + w and y0 <= (y1 + y2) / 2 < y0 + h]
            crops += 1
            for cond, view in (("nét", crop), ("mịn như điện thoại", phone(crop))):
                for m, detect in methods.items():
                    preds = [(names[c], x1, y1, x2, y2, s) for x1, y1, x2, y2, s, c in detect(view) if s >= CONF]
                    st = stats[(cond, m)]
                    for k in ACNE_KINDS:
                        for i, v in enumerate(match(preds, inside, k)):
                            st["by"][k][i] += v
                    counts = [{k: sum(1 for b in boxes if b[0] == k) for k in names} for boxes in (inside, preds)]
                    st["levels"].append((ORDER.index(byt_level(counts[0])), ORDER.index(byt_level(counts[1]))))
                    st["scars"][0] += sum(1 for b in preds if b[0] in SCARS)
                    st["scars"][1] += sum(1 for b in inside if b[0] in SCARS)
    print(f"{len(images)} ảnh {part} -> {crops} ảnh cận, ngưỡng {CONF}")
    for (cond, m), st in stats.items():
        tp, n_pred, n_gt = (sum(v[i] for v in st["by"].values()) for i in range(3))
        p, r = tp / max(n_pred, 1), tp / max(n_gt, 1)
        lv = st["levels"]
        print(f"[{cond}] {m}: P {p:.2f} R {r:.2f} F1 {2 * p * r / max(p + r, 1e-9):.2f} | mức đúng {sum(a == b for a, b in lv) / len(lv):.0%}, "
              f"nhẹ hơn {sum(b < a for a, b in lv) / len(lv):.0%}, nặng hơn {sum(b > a for a, b in lv) / len(lv):.0%} | "
              f"sẹo đoán / nhãn {st['scars'][0]} / {st['scars'][1]}")
        print("    " + " · ".join(f"{k} P{a / max(b, 1):.2f} R{a / max(c, 1):.2f}" for k, (a, b, c) in st["by"].items()))


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "val")
