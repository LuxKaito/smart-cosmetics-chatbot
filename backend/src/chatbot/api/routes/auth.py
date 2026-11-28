"""`GET /auth/me`: chatbot đang thấy người gọi là ai (BFF chuyển tiếp ở `GET /ai/auth/me`). Không có đường đăng nhập ở đây:
token do BFF của cửa hàng ký."""
from fastapi import APIRouter

from chatbot.api import customers
from chatbot.api.deps import IdentityDep, PoolDep
from chatbot.core.errors import AppError
from chatbot.schemas.auth import MeResponse

router = APIRouter(prefix="/auth", tags=["auth"])


@router.get("/me", response_model=MeResponse)
def me(identity: IdentityDep, pool: PoolDep):
    """Danh tính hiện tại, đọc từ token."""
    if identity.customer_id is None:
        return MeResponse(customer_id=None, full_name=None, is_guest=True)
    row = customers.find_customer(pool, identity.customer_id)
    if row is None:
        raise AppError("INVALID_TOKEN", "Tài khoản trong token không còn tồn tại.", 401)
    return MeResponse(customer_id=row["customer_id"], full_name=row["full_name"], is_guest=False)
