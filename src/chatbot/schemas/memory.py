from pydantic import BaseModel


class MemoryItem(BaseModel):
    """Một điều trợ lý đang nhớ về khách."""
    id: str
    kind: str                     # allergy | skin_state | preference | goal | feedback
    text: str
    since: str                    # thời điểm ISO 8601 (UTC), ví dụ 2026-12-06T17:38:58.810736Z
    about: list[str] = []


class ForgetResult(BaseModel):
    deleted: int
