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


# Mã khách lấy từ customer_sync (cùng mẫu với ai-bridge: KH + từ 4 chữ số); [0-9] thay vì \d như ở trên.
from chatbot.knowledge.customer_sync import CUSTOMER_ID_PATTERN, MAX_CUSTOMERS  # noqa: E402

CustomerId = Annotated[str, StringConstraints(pattern=CUSTOMER_ID_PATTERN)]


class KgCustomerSync(BaseModel):
    """Các mã khách vừa đổi bên cửa hàng (đăng ký, đổi hạng, đơn mới / đổi trạng thái)."""
    customer_ids: list[CustomerId] = Field(min_length=1, max_length=MAX_CUSTOMERS)


class KgCustomerSyncResult(BaseModel):
    customers: int                # khách đã ghi lại vào đồ thị
    orders: int                   # đơn của các khách đó đã ghi lại
    missing: list[str]            # mã khách không có trong PostgreSQL: không đụng tới đồ thị
    missing_products: list[str]   # sản phẩm của dòng hàng chưa có node Product: dòng đó bị bỏ
