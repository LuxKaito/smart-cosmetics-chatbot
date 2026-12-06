"""Route nội bộ cho backend cửa hàng (dịch vụ ai-bridge), chỉ nhận token dịch vụ `role: "service"`; có ở mọi APP_ENV."""
from fastapi import APIRouter

from chatbot.api.deps import ServiceDep
from chatbot.core.errors import AppError
from chatbot.knowledge import customer_sync, incremental
from chatbot.schemas.internal import KgCustomerSync, KgCustomerSyncResult, KgProductSync, KgProductSyncResult

router = APIRouter(prefix="/internal", tags=["internal"])


# `def` thường: driver Neo4j và model embedding là đồng bộ; FastAPI chạy hàm trong threadpool.
@router.post("/kg/products", response_model=KgProductSyncResult)
def sync_kg_products(body: KgProductSync, _service: ServiceDep):
    """Đồng bộ các sản phẩm vừa đổi từ PostgreSQL sang knowledge graph (không xoá đồ thị): thuộc tính, quan hệ, Product.text,
    embedding. Sản phẩm ngừng kinh doanh thôi được gợi ý; mã không có trong PostgreSQL nằm ở `missing`.
    Token khách / khách vãng lai: 403. Thiếu / sai token: 401."""
    try:
        return incremental.sync_products(body.product_ids)
    except incremental.ProductNameConflict as exc:
        raise AppError("KG_NAME_CONFLICT", str(exc), 409, {"conflicts": exc.conflicts}) from None


@router.post("/kg/customers", response_model=KgCustomerSyncResult)
def sync_kg_customers(body: KgCustomerSync, _service: ServiceDep):
    """Đồng bộ khách hàng + mọi đơn của họ từ PostgreSQL sang knowledge graph (không xoá đồ thị): thuộc tính, hạng, thành phố,
    đơn hàng, PURCHASED, BOUGHT_TOGETHER. Token khách / khách vãng lai: 403. Thiếu / sai token: 401."""
    return customer_sync.sync_customers(body.customer_ids)
