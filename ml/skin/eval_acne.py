"""Đo một mô hình phát hiện mụn trên tập đã chuẩn bị (`prepare_acne.py`), qua ĐÚNG đường suy luận của API.

Mô hình luôn được chạy bằng `chatbot.skin.models.AcneDetector.detect()` — cùng lớp mà API dùng (letterbox, chia ô, NMS),
nên con số ở đây là con số của hệ thống thật chứ không phải của một bộ validate khác.

Cách chấm (không phụ thuộc cách vẽ ô của từng mô hình):
  • một dự đoán ĐÚNG khi TÂM của nó nằm trong hình tròn của một nốt thật (bán kính nhãn, tối thiểu R_MIN px), mỗi nốt thật
    chỉ khớp một dự đoán, xét theo điểm tin cậy giảm dần;
  • tại ngưỡng đang dùng trong API: precision, recall, F1, sai số đếm nốt mỗi ảnh (MAE, độ lệch);
  • AP: diện tích dưới đường precision–recall khi hạ ngưỡng xuống CONF_FLOOR;
  • quét ngưỡng 0,05–0,90: ngưỡng cho F1 cao nhất (CHỌN ngưỡng trên tập val, rồi mới báo cáo trên test với ngưỡng đó);
  • tách theo mức độ nặng của ảnh (0–3) kèm số ảnh.

Chạy (từ thư mục gốc repo):
  uv run --project backend python ml/skin/eval_acne.py --name moi --model ml/skin/runs/.../best.onnx --split test
"""
from __future__ import annotations

import argparse
import json
import time
from pathlib import Path

import numpy as np
from PIL import Image

from chatbot.skin.models import CONF, AcneDetector

DATA = Path(__file__).parent / "data" / "acne_yolo"
RUNS = Path(__file__).parent / "runs"
R_MIN = 6.0          # px: nốt rất nhỏ vẫn có vùng khớp tối thiểu
CONF_FLOOR = 0.05    # ngưỡng thấp nhất khi vẽ đường precision–recall


def match(preds: list[tuple], lesions: list[list[float]]) -> list[bool]:
    """Với các dự đoán ĐÃ sắp theo điểm giảm dần: True nếu khớp một nốt thật chưa bị dùng."""
    if not lesions:
        return [False] * len(preds)
    gt = np.asarray(lesions, dtype=np.float32)
    radius = np.maximum(gt[:, 2], R_MIN)
    used = np.zeros(len(gt), dtype=bool)
    out = []
    for x1, y1, x2, y2, _ in preds:
        dist = np.hypot(gt[:, 0] - (x1 + x2) / 2, gt[:, 1] - (y1 + y2) / 2)
        dist[used | (dist > radius)] = np.inf
        j = int(dist.argmin())
        hit = bool(np.isfinite(dist[j]))
        if hit:
            used[j] = True
        out.append(hit)
    return out


def average_precision(scores: np.ndarray, hits: np.ndarray, n_gt: int) -> float:
    order = np.argsort(-scores)
    tp = np.cumsum(hits[order])
    fp = np.cumsum(~hits[order])
    recall = np.concatenate([[0.0], tp / max(n_gt, 1), [1.0]])
    precision = np.concatenate([[1.0], tp / np.maximum(tp + fp, 1), [0.0]])
    for i in range(len(precision) - 2, -1, -1):
        precision[i] = max(precision[i], precision[i + 1])
    return float(np.sum((recall[1:] - recall[:-1]) * precision[1:]))


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--name", required=True)
    ap.add_argument("--model", required=True, help="tệp .onnx")
    ap.add_argument("--split", default="test", choices=["train", "val", "test"])
    ap.add_argument("--conf", type=float, default=CONF, help="ngưỡng vận hành (mặc định = ngưỡng của API)")
    ap.add_argument("--limit", type=int, default=0, help="chỉ đo N ảnh đầu (thử nhanh)")
    args = ap.parse_args()

    model_path = Path(args.model)
    detector = AcneDetector(model_path.parent, model_file=model_path.name)
    rows = {k: v for k, v in json.loads((DATA / "lesions.json").read_text(encoding="utf-8")).items() if v["split"] == args.split}
    names = sorted(rows)[: args.limit or None]

    scores, hits, per_image = [], [], []
    started = time.perf_counter()
    for k, name in enumerate(names, 1):
        img = Image.open(DATA / "images" / args.split / name).convert("RGB")
        preds = sorted(detector.detect(img, conf=CONF_FLOOR), key=lambda p: -p[4])
        ok = match(preds, rows[name]["lesions"])
        scores += [p[4] for p in preds]
        hits += ok
        kept = [(p, h) for p, h in zip(preds, ok, strict=True) if p[4] >= args.conf]
        # khớp lại ở ngưỡng vận hành: chỉ các dự đoán đủ ngưỡng mới được giành nốt thật
        ok_at = match([p for p, _ in kept], rows[name]["lesions"])
        per_image.append({"name": name, "level": rows[name]["level"], "gt": len(rows[name]["lesions"]),
                          "pred": len(kept), "tp": int(sum(ok_at))})
        if k % 40 == 0:
            print(f"  {k}/{len(names)} ảnh · {(time.perf_counter() - started) / k:.2f} giây/ảnh", flush=True)
    seconds = (time.perf_counter() - started) / max(len(names), 1)

    def summary(items: list[dict]) -> dict:
        gt, pred, tp = (sum(i[key] for i in items) for key in ("gt", "pred", "tp"))
        precision, recall = tp / max(pred, 1), tp / max(gt, 1)
        errors = [i["pred"] - i["gt"] for i in items]
        return {"images": len(items), "lesions": gt, "predicted": pred,
                "precision": round(precision, 3), "recall": round(recall, 3),
                "f1": round(2 * precision * recall / max(precision + recall, 1e-9), 3),
                "count_mae": round(float(np.mean(np.abs(errors))), 2), "count_bias": round(float(np.mean(errors)), 2)}

    n_gt = sum(i["gt"] for i in per_image)
    # Quét ngưỡng: khớp theo điểm giảm dần nên các dự đoán >= t giữ nguyên kết quả khớp đã tính ở CONF_FLOOR.
    score_arr, hit_arr = np.asarray(scores), np.asarray(hits, dtype=bool)
    sweep = []
    for t in np.arange(0.05, 0.91, 0.05):
        keep = score_arr >= t
        tp, pred = int(hit_arr[keep].sum()), int(keep.sum())
        precision, recall = tp / max(pred, 1), tp / max(n_gt, 1)
        sweep.append({"conf": round(float(t), 2), "precision": round(precision, 3), "recall": round(recall, 3),
                      "f1": round(2 * precision * recall / max(precision + recall, 1e-9), 3)})
    best = max(sweep, key=lambda r: r["f1"])
    result = {
        "name": args.name, "model": str(model_path), "split": args.split, "conf": args.conf,
        "input_size": detector.input_size, "seconds_per_image_cpu": round(seconds, 2),
        "ap_center_match": round(average_precision(np.asarray(scores), np.asarray(hits, dtype=bool), n_gt), 3),
        "overall": summary(per_image),
        "best_f1_threshold": best, "sweep": sweep,
        "by_level": {str(lv): summary([i for i in per_image if i["level"] == lv]) for lv in sorted({i["level"] for i in per_image})},
    }
    RUNS.mkdir(parents=True, exist_ok=True)
    out = RUNS / f"eval_{args.name}_{args.split}.json"
    out.write_text(json.dumps({**result, "per_image": per_image}, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps(result, ensure_ascii=False, indent=1))
    print(f"-> {out}")


if __name__ == "__main__":
    main()
