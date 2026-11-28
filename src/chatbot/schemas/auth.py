from pydantic import BaseModel


class MeResponse(BaseModel):
    customer_id: str | None
    full_name: str | None
    is_guest: bool
