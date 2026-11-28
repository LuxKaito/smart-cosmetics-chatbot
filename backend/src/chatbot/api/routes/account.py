"""Tài khoản của khách đang đăng nhập: email nhận thư (thêm -> nhận mã -> xác minh, đổi, gỡ). Khách vãng lai: 401."""
from typing import Annotated

from fastapi import APIRouter, Depends

from chatbot.account import verify_email
from chatbot.api.deps import CustomerIdDep, PoolDep
from chatbot.schemas.account import CodeRequest, EmailRequest, EmailState

router = APIRouter(prefix="/account", tags=["account"])


def get_code_sender() -> verify_email.Sender:
    """Cách gửi thư chứa mã; bộ test thay bằng hàm giả qua `app.dependency_overrides`."""
    return verify_email.mail_sender()


SenderDep = Annotated[verify_email.Sender, Depends(get_code_sender)]


@router.get("/email", response_model=EmailState)
def get_email(customer_id: CustomerIdDep, pool: PoolDep):
    return verify_email.get_state(pool, customer_id)


@router.post("/email", response_model=EmailState)
def request_code(body: EmailRequest, customer_id: CustomerIdDep, pool: PoolDep, send: SenderDep):
    """Gửi mã 6 số tới email này. Email đang dùng (nếu có) vẫn nhận thư cho tới khi email mới được xác minh."""
    return verify_email.request_code(pool, customer_id, body.email, send)


@router.post("/email/verify", response_model=EmailState)
def verify(body: CodeRequest, customer_id: CustomerIdDep, pool: PoolDep):
    return verify_email.confirm_code(pool, customer_id, body.code)


@router.delete("/email/pending", response_model=EmailState)
def cancel_pending(customer_id: CustomerIdDep, pool: PoolDep):
    return verify_email.cancel_pending(pool, customer_id)


@router.delete("/email", response_model=EmailState)
def remove(customer_id: CustomerIdDep, pool: PoolDep):
    """Gỡ email nhận thư: từ giờ thư lịch hẹn không được gửi cho tài khoản này."""
    return verify_email.remove_email(pool, customer_id)
