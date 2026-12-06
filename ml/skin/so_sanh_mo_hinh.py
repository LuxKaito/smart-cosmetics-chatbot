"""So mô hình mụn cũ và mới theo các điều kiện ghi TRƯỚC khi huấn luyện, qua đúng đường chạy của API.

Đổi mô hình bằng SKIN_MODEL_DIR (thư mục chứa tệp cùng tên `MODEL_FILE`), không sửa code:
  uv run python ml/skin/so_sanh_mo_hinh.py do cu                                   # mô hình đi kèm (models/skin)
  SKIN_MODEL_DIR=ml/skin/runs/ung-vien uv run python ml/skin/so_sanh_mo_hinh.py do moi
  uv run python ml/skin/so_sanh_mo_hinh.py ket-luan cu moi                         # đối chiếu điều kiện

Các phép đo (`runs/so-sanh-mo-hinh/<nhãn>.json`):
1. AcneSCU test (27 ảnh, nhãn bác sĩ): mức QĐ 75 đúng / chấm nhẹ hơn bác sĩ, F1 trung bình 7 lớp (`eval_acne_types.py`).
2. ACNE04 test (88 ảnh: test_100 trừ 12 ảnh đã chuyển sang học): số nốt viêm + nang của hệ thống so với số nốt chuyên gia.
3. 1.000 mặt FFHQ bình thường: tỉ lệ ảnh bị chấm "vừa" trở lên.
4. 120 ảnh cận dính cánh mũi: số ảnh còn khung sẹo sát rãnh mũi.
5. Thời gian chạy `analyze_photos` mỗi ảnh (CPU).
"""
from __future__ import annotations

import json
import sys
import time
from pathlib import Path

import numpy as np
from PIL import Image

HERE = Path(__file__).parent
sys.path.insert(0, str(HERE))
OUT = HERE / "runs" / "so-sanh-mo-hinh"
A04 = HERE / "data" / "acne04"
CREASE = {"R": [129, 203, 98, 64, 48, 102, 49, 209], "L": [358, 423, 327, 294, 278, 331, 279, 429]}


def rank(a) -> np.ndarray:
    return np.argsort(np.argsort(a, kind="stable"), kind="stable").astype(float)


def spearman(a, b) -> float:
    return float(np.corrcoef(rank(a), rank(b))[0, 1])


def hayashi(n: int) -> int:
    return 0 if n <= 5 else 1 if n <= 20 else 2 if n <= 50 else 3


def measure_acnescu() -> dict:
    from eval_acne_types import evaluate, load

    from chatbot.skin.models import CONF, get_detector

    det = get_detector()
    images = load("test", det.names)
    raw = [det.detect(img, conf=0.05) for _, img, _ in images]
    stats, levels = evaluate(images, raw, det.names, CONF)
    return {"conf": CONF, "level_exact": levels["exact"], "level_under": levels["under"],
            "macro_f1": round(float(np.mean([s["f1"] for s in stats.values()])), 3), "per_class": stats}


def measure_acne04() -> dict:
    from chatbot.skin.analysis import analyze_photos
    from chatbot.skin.classify import LEVELS, SCARS, overall_acne_level

    meta = json.loads((A04 / "test_100.json").read_text(encoding="utf-8"))
    released = set(json.loads((A04 / "test_release_to_train.json").read_text(encoding="utf-8")))
    rows, seconds = [], []
    for name, m in sorted(meta.items()):
        if name in released:
            continue
        t0 = time.time()
        try:
            a = analyze_photos([((A04 / "test_100" / name).read_bytes(), m["landmarks"])])
        except Exception:                       # ảnh bị từ chối (không thấy da): cùng ảnh với mọi mô hình
            continue
        seconds.append(time.time() - t0)
        view = a["names"][0]
        dets = (a["detections"] if view == "front" else a["measures"]["sides"][view]["detections"] if view in ("left", "right")
                else a["measures"]["closeups"][0]["detections"])
        inflamed = sum(d["kind"] in ("papule", "pustule", "nodule") for d in dets)
        rows.append({"image": name, "expert_level": m["level"], "expert_count": m["expert_count"], "inflamed": inflamed,
                     "comedones": sum(d["kind"] in ("closed_comedo", "open_comedo") for d in dets),
                     "scars": sum(d["kind"] in SCARS for d in dets),
                     "system_level": LEVELS.index(overall_acne_level(a["acne_by_region"], a["measures"]))})
    return {"rows": rows, "seconds_median": round(float(np.median(seconds)), 2)}


def measure_ffhq() -> dict:
    from collections import Counter

    from chatbot.skin.classify import SCARS, byt_level
    from chatbot.skin.models import CONF, get_detector

    det = get_detector()
    levels = Counter()
    for path in sorted((HERE / "data" / "ffhq_wrinkle" / "images").glob("*.png")):
        found = det.detect(Image.open(path).convert("RGB"))
        levels[byt_level(dict(Counter(det.names[int(d[5])] for d in found if det.names[int(d[5])] not in SCARS and d[4] >= CONF)))] += 1
    n = sum(levels.values())
    return {"images": n, "levels": dict(levels), "moderate_or_worse": round((levels["vừa"] + levels["nặng"]) / n, 4)}


def measure_nose() -> dict:
    from chatbot.skin.analysis import _closeup
    from chatbot.skin.classify import SCARS
    from chatbot.skin.quality import QualityError

    lm = json.loads((HERE / "data" / "ffhq_wrinkle" / "landmarks478.json").read_text())
    n = near_imgs = 0
    for key in list(lm)[:60]:
        xy = np.asarray(lm[key])[:, :2] * 1024
        img = Image.open(HERE / "data" / "ffhq_wrinkle" / "images" / f"{key}.png").convert("RGB")
        eye = np.linalg.norm(xy[33] - xy[263])
        for side, ala_i, cheek_i in (("R", 129, 205), ("L", 358, 425)):
            cx, cy = xy[ala_i][0] * 0.6 + xy[cheek_i][0] * 0.4, xy[ala_i][1]
            w = 0.7 * eye
            box = tuple(int(v) for v in (cx - w / 2, cy - w * 2 / 3, cx + w / 2, cy + w * 2 / 3))
            crop = img.crop(box).resize((2250, 3000), Image.BICUBIC)
            try:
                r = _closeup(crop)
            except QualityError:
                continue
            n += 1
            pts = (xy[CREASE[side]] - box[:2]) * [2250 / (box[2] - box[0]), 3000 / (box[3] - box[1])] / [2250, 3000]
            near_imgs += any(float(np.min(np.hypot(pts[:, 0] - (d["box"][0] + d["box"][2]) / 2,
                                                   (pts[:, 1] - (d["box"][1] + d["box"][3]) / 2) * 4 / 3))) < 0.08
                             for d in r["detections"] if d["kind"] in SCARS)
    return {"crops": n, "scar_next_to_crease": near_imgs}


def summary(rows: list[dict]) -> dict:
    e = [r["expert_count"] for r in rows]
    inf = [r["inflamed"] for r in rows]
    severe = [r["inflamed"] for r in rows if r["expert_level"] >= 2]
    mild = [r for r in rows if r["expert_level"] == 0]
    return {"n": len(rows), "spearman": round(spearman(e, inf), 3),
            "within_one": round(float(np.mean([abs(hayashi(r["inflamed"]) - r["expert_level"]) <= 1 for r in rows])), 3),
            "severe_median_inflamed": float(np.median(severe)),
            "mild_moderate_or_worse": sum(r["system_level"] >= 2 for r in mild),        # mức QĐ 75 khách thấy: vừa / nặng
            "mild_median_inflamed": float(np.median([r["inflamed"] for r in mild]))}


def conclude(old: dict, new: dict) -> None:
    so, sn = summary(old["acne04"]["rows"]), summary(new["acne04"]["rows"])
    by_name = {r["image"]: r for r in old["acne04"]["rows"]}
    pairs = [(by_name[r["image"]], r) for r in new["acne04"]["rows"] if r["image"] in by_name]
    rng = np.random.default_rng(42)
    wins = 0
    for _ in range(2000):
        idx = rng.integers(0, len(pairs), len(pairs))
        o = spearman([pairs[i][0]["expert_count"] for i in idx], [pairs[i][0]["inflamed"] for i in idx])
        n = spearman([pairs[i][1]["expert_count"] for i in idx], [pairs[i][1]["inflamed"] for i in idx])
        wins += n > o
    p_better = wins / 2000
    a_old, a_new = old["acnescu"], new["acnescu"]
    gates = [
        ("1. AcneSCU: mức QĐ 75 đúng >= 70 %", a_new["level_exact"] >= 0.70),
        ("1. AcneSCU: chấm nhẹ hơn bác sĩ không tăng quá 1 ảnh", a_new["level_under"] <= a_old["level_under"] + 1 / 27 + 1e-9),
        ("1. AcneSCU: F1 trung bình không giảm quá 0,03", a_new["macro_f1"] >= a_old["macro_f1"] - 0.03),
        ("2. ACNE04: Spearman >= 0,60", sn["spearman"] >= 0.60),
        ("2. ACNE04: P(mới > cũ) >= 0,9 (bootstrap)", p_better >= 0.9),
        ("2. ACNE04: lệch <= 1 bậc >= 81,6 %", sn["within_one"] >= 0.816),
        ("2. ACNE04: trung vị viêm + nang mức 2–3 >= 14", sn["severe_median_inflamed"] >= 14),
        ("2. ACNE04: mức 0 chấm vừa+ <= 5", sn["mild_moderate_or_worse"] <= 5),
        ("2. ACNE04: mức 0 trung vị viêm + nang <= 2", sn["mild_median_inflamed"] <= 2),
        ("3. FFHQ: vừa+ không tăng quá 2 điểm %", new["ffhq"]["moderate_or_worse"] <= old["ffhq"]["moderate_or_worse"] + 0.02),
        ("4. Rãnh mũi: không tăng", new["nose"]["scar_next_to_crease"] <= old["nose"]["scar_next_to_crease"]),
        ("5. Thời gian: không tăng quá 20 %", new["acne04"]["seconds_median"] <= old["acne04"]["seconds_median"] * 1.2),
    ]
    print(json.dumps({"cu": {**{k: v for k, v in a_old.items() if k != "per_class"}, **so, "ffhq": old["ffhq"], "nose": old["nose"],
                             "seconds": old["acne04"]["seconds_median"]},
                      "moi": {**{k: v for k, v in a_new.items() if k != "per_class"}, **sn, "ffhq": new["ffhq"], "nose": new["nose"],
                              "seconds": new["acne04"]["seconds_median"]},
                      "p_moi_tot_hon": p_better}, ensure_ascii=False, indent=1))
    for name, ok in gates:
        print(("ĐẠT  " if ok else "TRƯỢT") + "  " + name)
    print("KẾT LUẬN:", "THAY MÔ HÌNH" if all(ok for _, ok in gates) else "GIỮ MÔ HÌNH CŨ")


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    if sys.argv[1] == "do":
        label = sys.argv[2]
        result = {"acnescu": measure_acnescu(), "acne04": measure_acne04(), "ffhq": measure_ffhq(), "nose": measure_nose()}
        (OUT / f"{label}.json").write_text(json.dumps(result, ensure_ascii=False, indent=1), encoding="utf-8")
        print(label, json.dumps({**{k: v for k, v in result["acnescu"].items() if k != "per_class"},
                                 **summary(result["acne04"]["rows"]), "ffhq": result["ffhq"], "nose": result["nose"]},
                                ensure_ascii=False))
    else:
        conclude(*(json.loads((OUT / f"{label}.json").read_text(encoding="utf-8")) for label in sys.argv[2:4]))


if __name__ == "__main__":
    main()
