"""Ghi nhớ dài hạn của chính khách đang đăng nhập: xem, xoá từng mục, xoá hết (quyền được biết và được quên)."""
from fastapi import APIRouter

from chatbot.api.deps import CustomerIdDep
from chatbot.core.errors import AppError
from chatbot.knowledge.client import get_graph
from chatbot.memory.queries import MEM_DELETE_ONE, MEM_EXISTS, MEM_LIST
from chatbot.memory.writer import forget_customer
from chatbot.schemas.memory import ForgetResult, MemoryItem

router = APIRouter(prefix="/memory", tags=["memory"])


# Path operation là `def` thường: driver Neo4j là đồng bộ; FastAPI chạy hàm `def` trong threadpool.
@router.get("", response_model=list[MemoryItem])
def list_memory(customer_id: CustomerIdDep):
    """Những điều trợ lý đang nhớ về bạn (còn hiệu lực), mới nhất trước. Khách vãng lai: 401 LOGIN_REQUIRED."""
    return get_graph().query(MEM_LIST, params={"customer_id": customer_id})


@router.delete("/{fact_id}", status_code=204)
def delete_memory(fact_id: str, customer_id: CustomerIdDep) -> None:
    """Xoá một ghi nhớ của mình. Ghi nhớ của khách khác = không tồn tại (404)."""
    graph = get_graph()
    if not graph.query(MEM_EXISTS, params={"customer_id": customer_id, "fact_id": fact_id})[0]["n"]:
        raise AppError("MEMORY_NOT_FOUND", "Không tìm thấy ghi nhớ này.", 404)
    graph.query(MEM_DELETE_ONE, params={"customer_id": customer_id, "fact_id": fact_id})


@router.delete("", response_model=ForgetResult)
def forget_everything(customer_id: CustomerIdDep):
    """Xoá toàn bộ ghi nhớ của mình (kể cả các bản đã hết hiệu lực)."""
    return {"deleted": forget_customer(customer_id)}
