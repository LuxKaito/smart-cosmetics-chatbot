"""Thân request / response của các route nội bộ /internal/* (chỉ backend cửa hàng gọi, bằng token dịch vụ)."""
from typing import Annotated

from pydantic import BaseModel, Field, StringConstraints

from chatbot.knowledge.incremental import MAX_PRODUCTS

# [0-9] thay vì \d: regex của pydantic (Rust) coi \d là chữ số Unicode, nhận cả "SP٠٠٠٠٠١"
PRODUCT_ID_PATTERN = r"^SP[0-9]{6}$"
ProductId = Annotated[str, StringConstraints(pattern=PRODUCT_ID_PATTERN)]


class KgProductSync(BaseModel):
    """Các mã sản phẩm vừa đổi bên cửa hàng (giá, tồn kho, ngừng bán, sản phẩm mới...)."""
    product_ids: list[ProductId] = Field(min_length=1, max_length=MAX_PRODUCTS)


class KgProductSyncResult(BaseModel):
    updated: int                  # sản phẩm đang kinh doanh đã ghi lại vào đồ thị
    deactivated: int              # sản phẩm is_active = false: ghi lại với in_stock = false, không còn được gợi ý
    missing: list[str]            # mã không có trong PostgreSQL: không đụng tới đồ thị
