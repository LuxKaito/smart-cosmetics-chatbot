from pydantic import BaseModel, Field


class CustomerOut(BaseModel):
    customer_id: str
    full_name: str


class DemoCustomer(CustomerOut):
    note: str


class DevLoginRequest(BaseModel):
    customer_id: str | None = Field(default=None, max_length=32, description="Mã khách; null = đăng nhập khách vãng lai")


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    customer: CustomerOut | None


class MeResponse(BaseModel):
    customer_id: str | None
    full_name: str | None
    is_guest: bool
