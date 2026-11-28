from collections.abc import Iterable, Iterator

from fastapi import APIRouter
from fastapi.sse import EventSourceResponse, ServerSentEvent

from chatbot.api.deps import ChatServiceDep, IdentityDep, PendingThreadDep, ThreadIdPath, TokenDep
from chatbot.chat.service import ChatEvent
from chatbot.core.errors import AppError
from chatbot.schemas.chat import ChatRequest, DecisionRequest, ThreadSummary, ThreadView

router = APIRouter(prefix="/chat", tags=["chat"])


def _sse(events: Iterable[ChatEvent]) -> Iterator[ServerSentEvent]:
    for event in events:
        yield ServerSentEvent(data=event.data, event=event.name)


# Các path operation là `def` thường: agent là đồng bộ; FastAPI chạy hàm `def` và generator `def` trong threadpool.
@router.post("/stream", response_class=EventSourceResponse)
def stream(body: ChatRequest, identity: IdentityDep, token: TokenDep, chat: ChatServiceDep) -> Iterator[ServerSentEvent]:
    """Gửi một tin nhắn, nhận luồng sự kiện (xem docs/api.md). Thread đang chờ xác nhận thì tin nhắn là câu trả lời cho thẻ.
    Token của request (đã kiểm ở `identity`) đi kèm lượt chạy để tool đặt lịch chuyển tiếp cho cửa hàng."""
    yield from _sse(chat.stream_turn(body.message, owner=identity.subject, customer_id=identity.customer_id, thread_id=body.thread_id,
                                     skin_analysis_id=body.skin_analysis_id, customer_token=token))


@router.post("/threads/{thread_id}/decision", response_class=EventSourceResponse)
def decide(thread_id: PendingThreadDep, body: DecisionRequest, identity: IdentityDep, token: TokenDep,
           chat: ChatServiceDep) -> Iterator[ServerSentEvent]:
    """Khách bấm Đồng ý / Từ chối trên thẻ xác nhận. 409 nếu thread không có thẻ nào đang chờ. Tool ghi chạy ở lượt này nên
    dùng token của chính request này."""
    yield from _sse(chat.stream_decision(body.decision, body.message, owner=identity.subject, customer_id=identity.customer_id,
                                         thread_id=thread_id, customer_token=token))


@router.get("/threads/{thread_id}", response_model=ThreadView)
def get_thread(thread_id: ThreadIdPath, identity: IdentityDep, chat: ChatServiceDep):
    """Hội thoại + thẻ đang chờ, để dựng lại trang sau khi tải lại. Thread của chủ thể khác = không tồn tại (404)."""
    view = chat.thread_view(identity.subject, thread_id)
    if view is None:
        raise AppError("THREAD_NOT_FOUND", "Không tìm thấy hội thoại này.", 404)
    return view


@router.get("/threads", response_model=list[ThreadSummary])
def list_threads(identity: IdentityDep, chat: ChatServiceDep):
    """Các hội thoại gần đây của người đang đăng nhập (mới nhất trước, tối đa 30), cho thanh "Gần đây"."""
    return chat.list_threads(identity.subject)


@router.delete("/threads/{thread_id}", status_code=204)
def delete_thread(thread_id: ThreadIdPath, identity: IdentityDep, chat: ChatServiceDep) -> None:
    """Xoá hẳn một hội thoại của mình (cả nội dung). Hội thoại của người khác = không tồn tại (404)."""
    if not chat.delete_thread(identity.subject, thread_id):
        raise AppError("THREAD_NOT_FOUND", "Không tìm thấy hội thoại này.", 404)
