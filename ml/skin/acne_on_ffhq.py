"""Mô hình mụn chấm mức QĐ 75/QĐ-BYT thế nào trên mặt người BÌNH THƯỜNG? (AcneSCU chỉ có ảnh người bị mụn.)

Chạy `AcneDetector` của API trên 1.000 ảnh FFHQ đã tải cho phần nếp nhăn (ảnh đời thường, mọi lứa tuổi), đếm từng loại tổn
thương trên CẢ ảnh (kể cả tóc / nền / môi, nên là cận trên của báo nhầm) rồi chấm mức bằng `classify.byt_level`.
FFHQ KHÔNG có nhãn mụn; mốc tham chiếu duy nhất: Quattrini et al. 2022 cho một bác sĩ da liễu chấm 2.307 ảnh FFHQ, khoảng
88 % là "không mụn". Tỉ lệ ảnh bị chấm "vừa" / "nặng" (mức khuyên gặp bác sĩ) là con số cần nhỏ.

Chạy:  uv run --project backend python ml/skin/acne_on_ffhq.py
"""
from __future__ import annotations

import json
from collections import Counter
from pathlib import Path

from PIL import Image

from chatbot.skin.classify import LEVELS, NODULAR, SCARS, byt_level
from chatbot.skin.models import CONF, get_detector

DATA = Path(__file__).parent / "data" / "ffhq_wrinkle"
RUNS = Path(__file__).parent / "runs"
CONFS = (0.10, 0.15, 0.20, 0.25)


def main() -> None:
    detector = get_detector()
    rows = []
    for k, path in enumerate(sorted((DATA / "images").glob("*.png")), 1):
        dets = detector.detect(Image.open(path).convert("RGB"), conf=min(CONFS))
        rows.append({"id": path.stem, "dets": [[detector.names[int(d[5])], round(float(d[4]), 3)] for d in dets]})
        if k % 200 == 0:
            print(f"  {k} ảnh", flush=True)
    out = {"images": len(rows), "conf": CONF, "by_threshold": {}}
    for conf in CONFS:
        levels, nodules = Counter(), 0
        for r in rows:
            counts = Counter(kind for kind, s in r["dets"] if s >= conf and kind not in SCARS)
            levels[byt_level(dict(counts))] += 1
            nodules += any(kind in NODULAR for kind in counts)
        out["by_threshold"][str(conf)] = {**{lv: round(levels[lv] / len(rows), 3) for lv in LEVELS},
                                          "any_nodule": round(nodules / len(rows), 3)}
    (RUNS / "acne_on_ffhq.json").write_text(json.dumps({**out, "per_image": rows}, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps(out, indent=1, ensure_ascii=False))


if __name__ == "__main__":
    main()
