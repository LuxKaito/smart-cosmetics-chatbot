from typing import Literal

from pydantic import BaseModel, Field, model_serializer

# Id thread do client đặt: không có ':' (server ghép "<sub>:<id>" làm id thật), nên không thể trỏ sang thread của chủ thể khác.
THREAD_ID_PATTERN = r"^[A-Za-z0-9_-]{1,64}$"


class ChatRequest(BaseModel):
    message: str = Field(min_length=1, max_length=2000)
    thread_id: str | None = Field(default=None, pattern=THREAD_ID_PATTERN)
    skin_analysis_id: str | None = Field(default=None, pattern=r"^SA-\d{8}-[0-9a-f]{6}$",
                                         description="Tin nhắn do thẻ Phân tích da gửi: lưu kèm để dựng lại thẻ khi mở lại hội thoại.")


class DecisionRequest(BaseModel):
    decision: Literal["approve", "reject"]
    message: str | None = Field(default=None, max_length=2000, description="Lời nhắn kèm khi reject (ví dụ \"đổi sang 15h\")")


class ToolCall(BaseModel):
    name: str
    args: dict


class ProductVariantCard(BaseModel):
    title: str
    price: int | None = None
    original_price: int | None = None
    available: bool
    image_url: str | None = None


class ProductCard(BaseModel):
    """Thẻ sản phẩm kèm câu trả lời (sự kiện `products` và `ThreadMessage.products`)."""
    product_id: str | None = None
    name: str
    brand: str | None = None
    volume: str | None = None
    price: int | None = None
    original_price: int | None = None
    rating: float | None = None
    sold_count: int = 0
    in_stock: bool = True
    image_url: str | None = None
    product_url: str | None = None
    variants: list[ProductVariantCard] = []


class ThreadMessage(BaseModel):
    role: Literal["user", "assistant"]
    text: str
    tool_calls: list[ToolCall] | None = None
    products: list[ProductCard] | None = None
    skin_analysis_id: str | None = None

    @model_serializer(mode="wrap")
    def _omit_empty(self, handler):
        data = handler(self)
        for key in ("tool_calls", "products", "skin_analysis_id"):
            if data.get(key) is None:
                data.pop(key, None)
        return data


class PendingAction(BaseModel):
    name: str
    args: dict
    description: str


class Pending(BaseModel):
    actions: list[PendingAction]


class ThreadView(BaseModel):
    thread_id: str
    messages: list[ThreadMessage]
    pending: Pending | None


class ThreadSummary(BaseModel):
    """Một dòng của danh sách "Gần đây"."""
    thread_id: str
    title: str
    updated_at: str
