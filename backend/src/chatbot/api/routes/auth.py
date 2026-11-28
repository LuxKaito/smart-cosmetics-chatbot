from fastapi import APIRouter

from chatbot.api import customers
from chatbot.api.deps import IdentityDep, PoolDep, SettingsDep
from chatbot.core.errors import AppError
from chatbot.core.security import create_access_token
from chatbot.schemas.auth import CustomerOut, DemoCustomer, DevLoginRequest, MeResponse, TokenResponse

# Chỉ được ghép vào ứng dụng khi APP_ENV=dev (xem chatbot/api/router.py): ở môi trường khác các đường dẫn này không tồn tại -> 404.
dev_router = APIRouter(prefix="/auth", tags=["auth (dev)"])
router = APIRouter(prefix="/auth", tags=["auth"])


@dev_router.get("/demo-customers", response_model=list[DemoCustomer])
def demo_customers(pool: PoolDep, settings: SettingsDep):
    """Danh sách khách mẫu (DEMO_CUSTOMER_IDS) cho bảng điều khiển thử, theo đúng thứ tự cấu hình."""
    return customers.demo_customers(pool, settings.demo_customer_ids)


@dev_router.post("/dev-login", response_model=TokenResponse)
def dev_login(body: DevLoginRequest, pool: PoolDep):
    """Đăng nhập không mật khẩu để thử: `customer_id` null = khách vãng lai; mã lạ -> 404."""
    if body.customer_id is None:
        return TokenResponse(access_token=create_access_token(None), customer=None)
    customer_id = body.customer_id.strip().upper()
    row = customers.find_customer(pool, customer_id)
    if row is None:
        raise AppError("CUSTOMER_NOT_FOUND", f"Không có khách hàng {customer_id}.", 404)
    return TokenResponse(access_token=create_access_token(row["customer_id"]), customer=CustomerOut(**row))


@router.get("/me", response_model=MeResponse)
def me(identity: IdentityDep, pool: PoolDep):
    """Danh tính hiện tại, đọc từ token."""
    if identity.customer_id is None:
        return MeResponse(customer_id=None, full_name=None, is_guest=True)
    row = customers.find_customer(pool, identity.customer_id)
    if row is None:
        raise AppError("INVALID_TOKEN", "Tài khoản trong token không còn tồn tại.", 401)
    return MeResponse(customer_id=row["customer_id"], full_name=row["full_name"], is_guest=False)
