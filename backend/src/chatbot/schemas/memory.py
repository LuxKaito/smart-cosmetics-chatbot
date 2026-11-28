from pydantic import BaseModel


class MemoryItem(BaseModel):
    """Một điều trợ lý đang nhớ về khách."""
    id: str
    kind: str                     # allergy | skin_state | preference | goal | feedback
    text: str
    since: str                    # YYYY-MM-DD
    about: list[str] = []


class ForgetResult(BaseModel):
    deleted: int
