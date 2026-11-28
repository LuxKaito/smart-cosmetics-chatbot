from pydantic import BaseModel


class Health(BaseModel):
    status: str = "ok"


class Ready(BaseModel):
    status: str                 # "ok" | "degraded"
    postgres: bool
    neo4j: bool
    redis: bool
    checkpointer: bool          # nơi lưu hội thoại + thẻ xác nhận đang chờ đúng như cấu hình và trả lời được
