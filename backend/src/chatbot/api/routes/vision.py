"""Ảnh trong khung chat: phân biệt ảnh sản phẩm / ảnh da, và tìm sản phẩm của cửa hàng từ ảnh khách chụp (model chạy trên máy
chủ; ảnh không lưu, không gửi cho dịch vụ ngoài). Ai có token cũng gọi được (kể cả khách vãng lai)."""
from __future__ import annotations

import logging

from fastapi import APIRouter

from chatbot.api.deps import IdentityDep, PoolDep, SettingsDep
from chatbot.api.images import load_image
from chatbot.chat.cards import product_cards_by_id
from chatbot.core.errors import AppError
from chatbot.knowledge.client import get_graph
from chatbot.schemas.vision import PhotoIn
from chatbot.skin.safety import UnsafeImageError, check_safe
from chatbot.vision.products import find_products, is_product_photo

router = APIRouter(prefix="/vision", tags=["vision"])
log = logging.getLogger(__name__)


def _safe_image(body: PhotoIn):
    img = load_image(body.image)
    try:
        check_safe(img)
    except UnsafeImageError as e:
        raise AppError("UNSAFE_IMAGE", e.message, 422) from None
    return img


@router.post("/kind")
def photo_kind(body: PhotoIn, identity: IdentityDep) -> dict:
    """`{kind: "product" | "skin"}` — ảnh chụp sản phẩm hay ảnh da / khuôn mặt."""
    return {"kind": "product" if is_product_photo(_safe_image(body)) else "skin"}


@router.post("/products")
def search_products(body: PhotoIn, identity: IdentityDep, pool: PoolDep, settings: SettingsDep) -> dict:
    """5 sản phẩm của cửa hàng giống ảnh nhất `{category, matches: [thẻ sản phẩm + score]}` để khách tự chọn đúng sản phẩm:
    độ giống không đủ tin để tự kết luận (xem `chatbot.vision.products`). `category`: nhóm công dụng đoán từ các sản phẩm đó."""
    img = _safe_image(body)
    try:
        ranked = find_products(img, settings.product_image_dir, k=5)
    except FileNotFoundError as e:
        log.error(str(e))
        raise AppError("IMAGE_INDEX_MISSING", "Chức năng tìm sản phẩm bằng ảnh đang bảo trì. Bạn thử lại sau nhé.", 503) from None
    cards = product_cards_by_id(get_graph(), pool, [pid for pid, _ in ranked])
    matches = [{**cards[pid], "score": round(score, 3)} for pid, score in ranked if pid in cards]
    return {"category": _category(ranked), "matches": matches}


def _category(ranked: list[tuple[str, float]]) -> str | None:
    """Nhóm sản phẩm (công dụng) đoán từ các sản phẩm giống ảnh nhất (danh mục trong đồ thị), cộng theo độ giống."""
    if not ranked:
        return None
    rows = get_graph().query("MATCH (p:Product)-[:HAS_CATEGORY]->(c:Category) WHERE p.product_id IN $ids "
                             "RETURN p.product_id AS product_id, c.id AS category", params={"ids": [pid for pid, _ in ranked]})
    category = {r["product_id"]: r["category"] for r in rows}
    votes: dict[str, float] = {}
    for pid, score in ranked:
        if pid in category:
            votes[category[pid]] = votes.get(category[pid], 0.0) + score
    return max(votes, key=votes.get) if votes else None
