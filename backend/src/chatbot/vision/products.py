"""Tìm sản phẩm trong kho từ ảnh khách chụp / gửi, bằng độ giống hình ảnh.

- Tìm: DINOv2-small (vector CLS 384 chiều). Chỉ mục gồm mọi ảnh sản phẩm của kho, bỏ ảnh dùng chung cho nhiều sản phẩm; ảnh
  khách -> cosine với mọi ảnh -> mỗi sản phẩm lấy ảnh giống nhất -> xếp hạng.
- Phân loại ảnh sản phẩm / ảnh da (để khung chat chuyển ảnh đúng chỗ): CLIP ViT-B/32 so với câu mô tả.
Độ giống không đủ tách "đúng sản phẩm" với "sản phẩm trông giống" (`ml/vision/eval_image_search.py`), nên API chỉ trả danh sách
giống nhất để khách tự xác nhận. Dựng chỉ mục: `chatbot build-image-index`.
"""
from __future__ import annotations

import hashlib
import io
import logging
import threading
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

import numpy as np
from PIL import Image

log = logging.getLogger(__name__)

SEARCH_MODEL = "facebook/dinov2-small"
KIND_MODEL = "clip-ViT-B-32"
INDEX_FILE = "index.npz"
SHARED_FROM = 0.95                               # ảnh gần như trùng ảnh của sản phẩm KHÁC: ảnh dùng chung, không đưa vào chỉ mục
THUMB_SUFFIX = "_grande"                         # CDN Haravan: ảnh 600 x 600, đủ rõ bao bì, nhẹ hơn ảnh gốc ~10 lần
# Câu mô tả để CLIP tách ảnh sản phẩm với ảnh da; thử trên ảnh mặt FFHQ, ảnh mụn ACNE04 và ảnh sản phẩm: nhầm dưới 1 %.
PRODUCT_PROMPTS = ("a photo of a skincare product bottle", "a photo of a cosmetic product package",
                   "a photo of a tube of cream", "a photo of a lipstick or makeup product", "a product photo with a white background")
SKIN_PROMPTS = ("a close-up photo of human facial skin", "a selfie photo of a face", "a close-up photo of acne on the skin",
                "a photo of a person's cheek", "a portrait photo of a person", "a photo of a person's face",
                "a close-up photo of a human face")


@lru_cache(maxsize=1)
def search_model():
    from transformers import AutoImageProcessor, AutoModel

    return AutoImageProcessor.from_pretrained(SEARCH_MODEL), AutoModel.from_pretrained(SEARCH_MODEL).eval()


def embed_images(images: list[Image.Image]) -> np.ndarray:
    """Vector tìm kiếm (DINOv2, `pooler_output` = token CLS sau LayerNorm), đã chuẩn hoá."""
    import torch

    processor, net = search_model()
    with torch.inference_mode():
        out = net(**processor(images=[im.convert("RGB") for im in images], return_tensors="pt"))
    vecs = out.pooler_output.float().numpy()
    return vecs / np.linalg.norm(vecs, axis=1, keepdims=True)


@lru_cache(maxsize=1)
def kind_model():
    from sentence_transformers import SentenceTransformer

    return SentenceTransformer(KIND_MODEL, device="cpu")


@lru_cache(maxsize=1)
def _prompt_vectors() -> tuple[np.ndarray, np.ndarray]:
    m = kind_model()
    enc = lambda texts: m.encode(list(texts), convert_to_numpy=True, normalize_embeddings=True)  # noqa: E731
    return enc(PRODUCT_PROMPTS), enc(SKIN_PROMPTS)


def is_product_photo(img: Image.Image) -> bool:
    """Ảnh chụp sản phẩm (True) hay ảnh da / khuôn mặt (False): so với câu mô tả gần nhất của mỗi nhóm."""
    vec = kind_model().encode([img.convert("RGB")], convert_to_numpy=True, normalize_embeddings=True)[0]
    product, skin = _prompt_vectors()
    return float((product @ vec).max()) > float((skin @ vec).max())


def thumb_url(url: str) -> str:
    stem, dot, ext = url.rpartition(".")
    return f"{stem}{THUMB_SUFFIX}.{ext}" if dot and "/" not in ext else url


def _cache_file(cache: Path, url: str) -> Path:
    return cache / (hashlib.sha1(url.encode()).hexdigest() + ".jpg")


def _download(url: str, target: Path) -> bool:
    import httpx

    for candidate in (thumb_url(url), url):
        try:
            r = httpx.get(candidate, timeout=30, follow_redirects=True)
            if r.status_code == 200:
                img = Image.open(io.BytesIO(r.content)).convert("RGB")
                img.thumbnail((600, 600))
                img.save(target, "JPEG", quality=90)
                return True
        except Exception as exc:
            log.warning(f"tải ảnh lỗi ({type(exc).__name__}): {candidate}")
    return False


def image_sources(pool) -> dict[str, str]:
    """{url ảnh: mã sản phẩm} — ảnh chính, bộ ảnh của sản phẩm đang bán, ảnh riêng của phân loại."""
    out: dict[str, str] = {}
    with pool.connection() as conn:
        for r in conn.execute("SELECT product_id, image_url, image_urls FROM products WHERE is_active").fetchall():
            for url in [r["image_url"], *(u.strip() for u in (r["image_urls"] or "").split("|"))]:
                if url:
                    out.setdefault(url, r["product_id"])
        for r in conn.execute("SELECT v.product_id, v.image_url FROM product_variants v JOIN products p USING (product_id) "
                              "WHERE p.is_active AND NOT v.image_is_fallback AND v.image_url IS NOT NULL").fetchall():
            out.setdefault(r["image_url"], r["product_id"])
    return out


def shared_images(vectors: np.ndarray, product_ids: np.ndarray, block: int = 512) -> np.ndarray:
    """Mặt nạ các ảnh gần như trùng (cosine >= SHARED_FROM) một ảnh của sản phẩm KHÁC — banner, ảnh thương hiệu dùng chung."""
    out = np.zeros(len(vectors), dtype=bool)
    for i in range(0, len(vectors), block):
        sim = vectors[i:i + block] @ vectors.T
        out[i:i + block] = ((sim >= SHARED_FROM) & (product_ids[i:i + block, None] != product_ids[None, :])).any(axis=1)
    return out


def index_mask(vectors: np.ndarray, product_ids: np.ndarray) -> np.ndarray:
    """Ảnh đưa vào chỉ mục: bỏ ảnh dùng chung, NHƯNG sản phẩm nào chỉ có ảnh dùng chung (sản phẩm anh em chung một ảnh bao bì)
    vẫn giữ ảnh đầu tiên của nó — ảnh chính, vì `image_sources` liệt kê ảnh chính trước — để sản phẩm đó vẫn tìm được."""
    keep = ~shared_images(vectors, product_ids)
    covered = set(product_ids[keep])
    for i, pid in enumerate(product_ids):
        if pid not in covered:
            keep[i] = True
            covered.add(pid)
    return keep


def build_index(pool, out_dir: Path, workers: int = 4) -> dict:
    """Tải ảnh (đệm theo URL), tính vector, bỏ ảnh dùng chung, ghi `out_dir/index.npz`. Trả số liệu của lần dựng."""
    sources = image_sources(pool)
    cache = out_dir / "cache"
    cache.mkdir(parents=True, exist_ok=True)
    missing = [u for u in sources if not _cache_file(cache, u).exists()]
    with ThreadPoolExecutor(max_workers=workers) as ex:
        ok = sum(ex.map(lambda u: _download(u, _cache_file(cache, u)), missing))
    urls = np.array([u for u in sources if _cache_file(cache, u).exists()])
    vectors = np.concatenate([embed_images([Image.open(_cache_file(cache, u)) for u in urls[i:i + 32]])
                              for i in range(0, len(urls), 32)])
    product_ids = np.array([sources[u] for u in urls])
    keep = index_mask(vectors, product_ids)
    np.savez_compressed(out_dir / INDEX_FILE, vectors=vectors[keep].astype(np.float16), product_ids=product_ids[keep],
                        urls=urls[keep], model=SEARCH_MODEL)
    return {"images": int(keep.sum()), "shared_dropped": int((~keep).sum()), "products": len(set(product_ids[keep])),
            "downloaded": ok, "failed": len(missing) - ok}


@dataclass
class ImageIndex:
    vectors: np.ndarray                         # (số ảnh, số chiều của model) đã chuẩn hoá
    product_ids: np.ndarray

    def search(self, vec: np.ndarray, k: int = 5) -> list[tuple[str, float]]:
        """[(mã sản phẩm, độ giống)] — mỗi sản phẩm lấy ảnh giống nhất, xếp giảm dần."""
        scores = self.vectors.astype(np.float32) @ vec
        best: dict[str, float] = {}
        for i in np.argsort(-scores)[: k * 20]:
            pid = str(self.product_ids[i])
            if pid not in best:
                best[pid] = float(scores[i])
            if len(best) == k:
                break
        return list(best.items())


_lock = threading.Lock()


@lru_cache(maxsize=1)
def load_index(path: Path) -> ImageIndex:
    with _lock:
        data = np.load(path)
        if str(data["model"]) != SEARCH_MODEL:              # chỉ mục dựng bằng mô hình khác: vector không so được với nhau
            raise FileNotFoundError(f"Chỉ mục {path} dựng bằng {data['model']}; chạy lại `chatbot build-image-index`.")
        return ImageIndex(vectors=data["vectors"], product_ids=data["product_ids"])


def find_products(img: Image.Image, index_dir: Path, k: int = 5) -> list[tuple[str, float]]:
    """Ném FileNotFoundError khi chưa dựng chỉ mục."""
    path = index_dir / INDEX_FILE
    if not path.exists():
        raise FileNotFoundError(f"Chưa có chỉ mục ảnh sản phẩm ({path}); chạy `chatbot build-image-index`.")
    return load_index(path).search(embed_images([img])[0], k)
