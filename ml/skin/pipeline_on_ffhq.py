"""Chạy TOÀN BỘ đường xử lý ảnh của API trên 1.000 mặt người thật (FFHQ + điểm mốc MediaPipe từ `landmarks_ffhq.py`).

Đo:
  • bao nhiêu ảnh bị bước kiểm tra chất lượng từ chối, vì lý do gì (FFHQ là ảnh đời thường, nhiều ảnh nghiêng mặt);
  • số nốt mụn mô hình báo TRONG vùng da (sau khi API loại nốt trên môi / mắt / tóc / nền) -> tỉ lệ báo nhầm thực tế;
  • phân bố độ bóng dầu vùng chữ T / chữ U và tỉ lệ ảnh bị suy ra "dầu" chỉ từ ảnh;
  • phân bố độ đỏ theo vùng ở vài giá trị DELTA -> chọn DELTA và điểm cắt mức theo mặt bằng chung;
  • ba điểm neo căn mặt lấy từ MediaPipe lệch bao nhiêu so với điểm mốc gốc của FFHQ (dlib).

Chạy:  uv run --project backend python ml/skin/pipeline_on_ffhq.py
"""
from __future__ import annotations

import io
import json
import time
from collections import Counter
from pathlib import Path

import numpy as np
from PIL import Image

from chatbot.skin import analysis as A
from chatbot.skin.classify import ACNE_CUTS, ACNE_FROM
from chatbot.skin.quality import QualityError, face_crop
from chatbot.skin.redness import redness_by_region
from chatbot.skin.regions import REGIONS, region_masks, validate_landmarks
from chatbot.skin.wrinkles import anchors_from_mesh

DATA = Path(__file__).parent / "data" / "ffhq_wrinkle"
RUNS = Path(__file__).parent / "runs"
DELTAS = (6.0, 8.0, 10.0, 12.0)


def main() -> None:
    marks = json.loads((DATA / "landmarks478.json").read_text(encoding="utf-8"))
    split = json.loads((DATA / "split.json").read_text(encoding="utf-8"))
    rejected, rows, anchor_err, seconds = Counter(), [], [], []
    for k, image_id in enumerate(sorted(marks), 1):
        img = Image.open(DATA / "images" / f"{image_id}.png").convert("RGB")
        buf = io.BytesIO()
        img.save(buf, "JPEG", quality=92)                      # như trình duyệt gửi lên
        xy = validate_landmarks(marks[image_id])
        mesh = np.stack(anchors_from_mesh(xy, *img.size))
        ref = np.array([split[image_id][n] for n in ("eye_l", "eye_r", "mouth")])
        anchor_err.append(float(np.abs(mesh - ref).max()))
        started = time.perf_counter()
        try:
            result = A.analyze_image(buf.getvalue(), marks[image_id])
        except QualityError as e:
            rejected[e.code] += 1
            continue
        seconds.append(time.perf_counter() - started)
        crop, local = face_crop(img, xy)
        masks = region_masks(local, crop.width, crop.height)
        rows.append({"id": image_id, "acne": result["acne_by_region"], "shine": result["shine"],
                     "zone_T": result["zones"]["T"]["label"], "zone_U": result["zones"]["U"]["label"],
                     "yaw": result["quality"]["yaw"],
                     "redness": {str(d): redness_by_region(crop, masks, d) for d in DELTAS}})
        if k % 100 == 0:
            print(f"  {k} ảnh · đạt {len(rows)}", flush=True)

    totals = np.array([sum(r["acne"].values()) for r in rows])
    summary = {
        "images": len(marks), "passed_quality": len(rows), "rejected": dict(rejected.most_common()),
        "seconds_per_image": round(float(np.mean(seconds)), 2),
        "anchor_vs_ffhq_px": {"median": round(float(np.median(anchor_err)), 1), "p95": round(float(np.percentile(anchor_err, 95)), 1)},
        "acne_in_skin_regions": {
            "median": float(np.median(totals)), "mean": round(float(totals.mean()), 2), "p90": float(np.percentile(totals, 90)),
            f"share_below_{ACNE_FROM}": round(float((totals < ACNE_FROM).mean()), 3),
            f"share_{ACNE_FROM}_to_{ACNE_CUTS[0] - 1}": round(float(((totals >= ACNE_FROM) & (totals < ACNE_CUTS[0])).mean()), 3),
            f"share_{ACNE_CUTS[0]}_or_more": round(float((totals >= ACNE_CUTS[0]).mean()), 3),
            f"share_{ACNE_CUTS[1]}_or_more": round(float((totals >= ACNE_CUTS[1]).mean()), 3)},
        "oil_from_photo": {"T_oily_share": round(float(np.mean([r["zone_T"] == "dầu" for r in rows])), 3),
                           "U_oily_share": round(float(np.mean([r["zone_U"] == "dầu" for r in rows])), 3),
                           "shine_percentiles_50_75_90_95": {
                               reg: [round(float(v), 4) for v in np.percentile([r["shine"][reg] for r in rows], [50, 75, 90, 95])]
                               for reg in REGIONS}},
        "redness_percentiles_50_75_90_95": {
            str(d): {reg: [round(float(v), 4) for v in np.percentile([r["redness"][str(d)][reg] for r in rows], [50, 75, 90, 95])]
                     for reg in REGIONS} for d in DELTAS},
    }
    (RUNS / "pipeline_on_ffhq.json").write_text(json.dumps({**summary, "per_image": rows}, ensure_ascii=False, indent=1),
                                                 encoding="utf-8")
    print(json.dumps(summary, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
