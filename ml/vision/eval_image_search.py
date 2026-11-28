"""Đo tìm sản phẩm bằng ảnh (`chatbot.vision.products`) theo đúng hai câu hỏi của khách: sản phẩm CÓ trong kho thì có ra đúng
không, và sản phẩm KHÔNG có trong kho thì độ giống cao tới đâu (để biết có tự kết luận "có / không" được hay không).

1. Ảnh tổng hợp: ảnh bao bì (ảnh chính) của sản phẩm, biến đổi cho giống ảnh khách chụp (cắt lệch, xoay, đặt trên nền, đổi
   sáng / màu / tương phản, làm mờ, thu nhỏ, nén JPEG).
   - có trong kho: tìm trong chỉ mục đầy đủ -> đúng ở vị trí 1 / trong 5 kết quả đầu, độ giống.
   - không có trong kho: tìm trong chỉ mục đã bỏ MỌI ảnh của sản phẩm đó -> độ giống cao nhất với sản phẩm khác.
   Ảnh thử sinh ra từ chính ảnh trong kho nên con số "có trong kho" lạc quan hơn ảnh chụp thật.
2. Ảnh nguồn khác (nếu có `data/seed_hasaki/products.xlsx`): ảnh Hasaki của sản phẩm cùng hãng, tên gần trùng (>= 0,8) với
   sản phẩm trong kho, và ảnh của sản phẩm thuộc hãng kho không bán. Ghép theo tên nên có cặp lệch dung tích / phiên bản.
Chạy (từ gốc repo, sau `chatbot build-image-index`): uv run --project backend python ml/vision/eval_image_search.py [số ảnh, 300]
"""
from __future__ import annotations

import hashlib
import io
import json
import random
import re
import sys
import unicodedata
from difflib import SequenceMatcher
from pathlib import Path

import numpy as np
from PIL import Image, ImageEnhance, ImageFilter

HERE = Path(__file__).parent
ROOT = HERE.parent.parent
THRESHOLDS = (0.75, 0.8, 0.85, 0.875, 0.9)


def as_photo(img: Image.Image, rng: random.Random) -> Image.Image:
    img = img.convert("RGB")
    w, h = img.size
    cw, ch = int(w * rng.uniform(0.6, 0.9)), int(h * rng.uniform(0.6, 0.9))
    x, y = rng.randint(0, w - cw), rng.randint(0, h - ch)
    img = img.crop((x, y, x + cw, y + ch)).rotate(rng.uniform(-25, 25), expand=True, fillcolor=(255, 255, 255))
    bg = Image.new("RGB", (int(img.width * 1.6), int(img.height * 1.6)), tuple(rng.randint(60, 230) for _ in range(3)))
    bg.paste(img, ((bg.width - img.width) // 2 + rng.randint(-40, 40), (bg.height - img.height) // 2 + rng.randint(-40, 40)))
    img = ImageEnhance.Brightness(bg).enhance(rng.uniform(0.6, 1.3))
    img = ImageEnhance.Color(img).enhance(rng.uniform(0.7, 1.2))
    img = ImageEnhance.Contrast(img).enhance(rng.uniform(0.7, 1.2)).filter(ImageFilter.GaussianBlur(rng.uniform(0.5, 2.0)))
    img.thumbnail((rng.randint(256, 480),) * 2)
    buf = io.BytesIO()
    img.save(buf, "JPEG", quality=rng.randint(50, 80))
    return Image.open(buf)


def report(name: str, pos: list[tuple[bool, bool, float]], neg: list[float]) -> dict:
    top1 = np.array([a for a, _, _ in pos])
    score = np.array([s for _, _, s in pos])
    neg = np.array(neg)
    out = {"in_stock": len(pos), "top1": round(float(top1.mean()), 3), "top5": round(float(np.mean([b for _, b, _ in pos])), 3),
           "absent": len(neg), "absent_best_p50_p95": np.percentile(neg, [50, 95]).round(3).tolist(), "thresholds": {}}
    print(f"{name}: {len(pos)} sp có trong kho -> đúng ở vị trí 1 {out['top1']:.0%}, trong 5 kết quả đầu {out['top5']:.0%}; "
          f"{len(neg)} sp không có -> độ giống cao nhất p50 / p95 {out['absent_best_p50_p95']}")
    for t in THRESHOLDS:
        row = {"found_right": float(np.mean((score >= t) & top1)), "found_wrong": float(np.mean((score >= t) & ~top1)),
               "absent_said_found": float(np.mean(neg >= t))}
        out["thresholds"][str(t)] = {k: round(v, 3) for k, v in row.items()}
        print(f"  nếu báo 'có' từ {t}: có trong kho -> đúng sp {row['found_right']:.0%}, sai sp {row['found_wrong']:.0%} | "
              f"không có trong kho -> báo nhầm 'có' {row['absent_said_found']:.0%}")
    return out


def synthetic(index, urls, cache, main, n: int, embed) -> dict:
    from chatbot.vision.products import ImageIndex, _cache_file

    rng = random.Random(7)
    cands = sorted(i for i, u in enumerate(urls) if str(u) in main)
    rng.shuffle(cands)
    pos, neg = [], []
    for i in cands[:n]:
        vec = embed([as_photo(Image.open(_cache_file(cache, str(urls[i]))), rng)])[0]
        pid = str(index.product_ids[i])
        ranked = index.search(vec, k=5)
        pos.append((ranked[0][0] == pid, pid in [p for p, _ in ranked], ranked[0][1]))
        others = index.product_ids != index.product_ids[i]
        neg.append(ImageIndex(index.vectors[others], index.product_ids[others]).search(vec, k=1)[0][1])
    return report("ảnh tổng hợp", pos, neg)


def _norm(s) -> str:
    s = unicodedata.normalize("NFKD", str(s or "").lower().replace("đ", "d"))
    return re.sub(r"[^a-z0-9]+", " ", "".join(c for c in s if not unicodedata.combining(c))).strip()


def _fetch(url: str, folder: Path) -> Image.Image | None:
    import httpx

    f = folder / (hashlib.sha1(url.encode()).hexdigest() + ".jpg")
    for _ in range(3):
        if f.exists():
            break
        try:
            r = httpx.get(url, timeout=30, follow_redirects=True)
            if r.status_code == 200:
                Image.open(io.BytesIO(r.content)).convert("RGB").save(f, "JPEG", quality=90)
        except Exception:
            pass
    return Image.open(f) if f.exists() else None


def other_source(index, catalog: list[tuple[str, str, str]], embed, n_absent: int = 300) -> dict | None:
    import openpyxl

    xlsx = ROOT / "data" / "seed_hasaki" / "products.xlsx"
    if not xlsx.exists():
        return None
    rows = openpyxl.load_workbook(xlsx, read_only=True).worksheets[0].iter_rows(values_only=True)
    head = next(rows)
    by_brand: dict[str, list[tuple[str, str]]] = {}
    for pid, name, brand in catalog:
        by_brand.setdefault(_norm(brand), []).append((pid, _norm(name)))
    pairs, absent = [], []
    for r in rows:
        h = dict(zip(head, r, strict=False))
        if not h["image_url"]:
            continue
        cands = by_brand.get(_norm(h["brand"]), [])
        if not cands:
            absent.append(h["image_url"])
            continue
        ratio, pid = max((SequenceMatcher(None, _norm(h["product_name_vn"]), name).ratio(), pid) for pid, name in cands)
        if ratio >= 0.8:
            pairs.append((h["image_url"], pid))
    folder = HERE / "data" / "hasaki"
    folder.mkdir(parents=True, exist_ok=True)
    pos, neg = [], []
    for url, pid in pairs:
        if (img := _fetch(url, folder)) is not None:
            ranked = index.search(embed([img])[0], k=5)
            pos.append((ranked[0][0] == pid, pid in [p for p, _ in ranked], ranked[0][1]))
    for url in random.Random(1).sample(absent, min(n_absent, len(absent))):
        if (img := _fetch(url, folder)) is not None:
            neg.append(index.search(embed([img])[0], k=1)[0][1])
    return report("ảnh Hasaki", pos, neg)


def main() -> None:
    import psycopg

    from chatbot.core.config import get_settings
    from chatbot.vision.products import INDEX_FILE, SEARCH_MODEL, embed_images, load_index

    n = int(sys.argv[1]) if len(sys.argv) > 1 else 300
    settings = get_settings()
    index_dir = settings.product_image_dir
    index = load_index(index_dir / INDEX_FILE)
    urls = np.load(index_dir / INDEX_FILE)["urls"]
    with psycopg.connect(settings.postgres_uri) as conn:
        rows = conn.execute("SELECT product_id, product_name_vn, brand, image_url FROM products WHERE is_active").fetchall()
    main_images = {r[3] for r in rows if r[3]}
    result = {"model": SEARCH_MODEL, "images": len(urls),
              "synthetic": synthetic(index, urls, index_dir / "cache", main_images, n, embed_images),
              "other_source": other_source(index, [(r[0], r[1], r[2]) for r in rows], embed_images)}
    out = HERE / "runs"
    out.mkdir(exist_ok=True)
    (out / "eval_image_search.json").write_text(json.dumps(result, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"-> {out / 'eval_image_search.json'}")


if __name__ == "__main__":
    main()
