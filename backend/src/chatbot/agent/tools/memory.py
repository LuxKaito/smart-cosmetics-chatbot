"""Tool trí nhớ dài hạn — chỉ đọc ghi nhớ CÒN HIỆU LỰC của chính khách đang đăng nhập."""
from langchain.tools import ToolRuntime, tool

from chatbot.agent.context import CustomerContext
from chatbot.agent.tools._shared import _cid, _json
from chatbot.knowledge.client import get_embeddings, get_graph
from chatbot.memory.queries import MEM_ALLERGIES, MEM_RECALL, ensure_memory_schema


@tool
def recall_user_facts(runtime: ToolRuntime[CustomerContext], query: str = "") -> str:
    """TRÍ NHỚ DÀI HẠN về khách đang đăng nhập: những điều khách từng chia sẻ ở các phiên TRƯỚC
    (dị ứng, tình trạng da gần đây, sở thích mùi/kết cấu, mục tiêu chăm da, phản hồi sản phẩm), xếp theo độ liên quan.
    Các ghi nhớ còn hiệu lực ĐÃ có trong "GHI NHỚ VỀ KHÁCH" của ngữ cảnh phiên — KHÔNG cần gọi tool này trước khi gợi ý; chỉ gọi
    khi khách hỏi lại điều bạn nhớ về một chủ đề cụ thể.

    Args:
        query: chủ đề cần nhớ lại, ví dụ "dị ứng thành phần", "tình trạng da", "sở thích nước hoa". Để trống = tổng quát.
    """
    cid = _cid(runtime)
    if not cid:
        return "Khách chưa đăng nhập — không có trí nhớ dài hạn."
    ensure_memory_schema()
    graph = get_graph()
    qvec = [float(x) for x in get_embeddings().embed_query(query or "dị ứng, tình trạng da, sở thích, mục tiêu của khách")]
    rows = graph.query(MEM_RECALL, params={"customer_id": cid, "qvec": qvec, "k": 8})
    allergies = graph.query(MEM_ALLERGIES, params={"customer_id": cid})
    if not rows and not allergies:
        return "Chưa có ghi nhớ dài hạn nào về khách này (khách chưa từng chia sẻ thông tin cá nhân)."
    return _json({"ghi_nho_con_hieu_luc": rows, "di_ung_luon_phai_ton_trong": allergies})
