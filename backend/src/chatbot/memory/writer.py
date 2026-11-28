"""Memory-writer: trích fact bền vững từ một lượt hội thoại bằng structured output rồi ghi vào memory graph.

Chạy SAU KHI đã trả lời khách (lượt được tầng 1–2 trả lời soạn sẵn thì bỏ qua — không có gì đáng nhớ).
`about` được grounding qua `resolve_entities` (chỉ nhãn public) trước khi tạo cạnh `[:ABOUT]`.
Kèm `forget_customer()` — quyền được quên (privacy).
"""
import logging
import uuid
from datetime import datetime, timezone
from functools import lru_cache
from typing import Literal

from pydantic import BaseModel, Field

from chatbot.core.config import get_settings
from chatbot.knowledge.client import get_embeddings, get_graph
from chatbot.knowledge.entity_resolution import resolve_entities
from chatbot.llm.factory import advisor_models, rotation_enabled, structured
from chatbot.llm.key_pool import is_key_error, is_overload_error
from chatbot.memory.queries import MEM_ABOUT, MEM_CLOSE_CONFLICT, MEM_EPISODE, MEM_FACT, ensure_memory_schema

log = logging.getLogger(__name__)


class MemFact(BaseModel):
    """Một ghi nhớ dài hạn về CHÍNH khách hàng."""
    kind: Literal["allergy", "skin_state", "preference", "goal", "feedback"]
    topic: str = Field(description="khoá chủ đề NGẮN, không dấu, để so trùng fact cùng chủ đề: 'retinol', 'skin_condition', 'perfume_scent'...")
    text: str = Field(description="fact trọn vẹn một câu, tiếng Việt, đủ hiểu khi đọc lại sau nhiều tuần")
    about: list[str] = Field(default_factory=list, description="tên thành phần / loại da / loại sản phẩm / thương hiệu được nhắc tới (nguyên văn), nếu có")
    confidence: float = Field(ge=0, le=1)


class MemExtraction(BaseModel):
    facts: list[MemFact] = Field(default_factory=list)


MEM_EXTRACT_PROMPT = """Bạn trích xuất GHI NHỚ DÀI HẠN về khách hàng từ một lượt hội thoại tư vấn mỹ phẩm.
CHỈ lấy fact bền vững về CHÍNH khách: dị ứng/kích ứng với thành phần (kind=allergy), tình trạng da-tóc hiện tại (skin_state),
sở thích lâu dài về mùi/kết cấu/thương hiệu/phong cách (preference), mục tiêu chăm sóc (goal), phản hồi về sản phẩm ĐÃ dùng (feedback).
KHÔNG lấy: câu hỏi về sản phẩm, ngân sách nêu một lần cho một câu hỏi, thông tin suy ra được từ đơn hàng, chuyện phiếm.
Khách phủ định / cập nhật trạng thái cũ ("da mình ổn rồi", "giờ mình hết thích mùi ngọt") -> vẫn tạo fact MỚI mô tả trạng thái
hiện tại với CÙNG topic của trạng thái cũ. Không có gì đáng nhớ -> trả facts rỗng."""

MEM_ABOUT_LABELS = ["Ingredient", "SkinType", "Category", "Brand", "Benefit", "Product"]


@lru_cache
def _extractors() -> list:
    """Một `invoke(messages)` -> `MemExtraction` cho MỖI model của Advisor (model chính rồi model dự phòng);
    dùng chung bể key với Advisor khi bật xoay key."""
    settings = get_settings()
    rotate = "memory" in settings.features and rotation_enabled(settings.features)
    return [structured(MemExtraction, name, rotate=rotate) for name in advisor_models()]


def _extract(messages: list):
    """Model chính quá tải hoặc key của nó không dùng được thì thử model dự phòng, để một lần nghẽn không làm mất ghi nhớ của cả
    lượt."""
    last: Exception | None = None
    for extractor in _extractors():
        try:
            return extractor(messages)
        except Exception as exc:
            last = exc
            if not (is_overload_error(exc) or is_key_error(exc)):
                raise
    raise last or RuntimeError("không có model nào cho memory-writer")


def _ground_abouts(names: list[str]) -> list[str]:
    """Khớp CHÍNH XÁC (không phân biệt hoa thường) trước, fuzzy sau — DB có cả node gõ sai chính tả
    ('Niacianamide') nên fuzzy top-1 có thể trượt sang node lỗi."""
    ids = []
    for name in names[:4]:
        exact = get_graph().query(
            "MATCH (t) WHERE toLower(t.id) = toLower($n) AND (t:Ingredient OR t:SkinType OR t:Category "
            "OR t:Brand OR t:Benefit OR t:Product) RETURN t.id AS id LIMIT 1", params={"n": name.strip()})
        if exact:
            ids.append(exact[0]["id"])
            continue
        hit = resolve_entities(name, MEM_ABOUT_LABELS, 1)
        if hit and hit[0]["score"] > 1.0:
            ids.append(hit[0]["value"])
    return ids


def write_memory(customer_id: str, user_text: str, assistant_text: str = "") -> int:
    """Trích + ghi fact của MỘT lượt hội thoại. Trả về số fact đã ghi (0 nếu không có gì đáng nhớ)."""
    if not customer_id or len((user_text or "").strip()) < 8:
        return 0
    try:
        out = _extract(
            [("system", MEM_EXTRACT_PROMPT),
             ("human", f"KHÁCH NÓI: {user_text}\n\nTRỢ LÝ ĐÁP (tham khảo ngữ cảnh): {assistant_text[:400]}")])
    except Exception as exc:
        t = f"{type(exc).__name__}: {exc}".lower()
        if "429" in t or "quota" in t or "resource_exhausted" in t:
            raise                                  # hết hạn mức: để tầng gọi ghi nhận lỗi, không coi như "không có gì đáng nhớ"
        log.warning(f"🧠 memory-writer lỗi ({type(exc).__name__}) — bỏ qua lượt này")
        return 0
    facts = [f for f in (out.facts if out else []) if f.confidence >= 0.6]
    if not facts:
        return 0
    ensure_memory_schema()
    graph, embeddings = get_graph(), get_embeddings()
    now = datetime.now(timezone.utc).isoformat()
    eid = f"EP-{uuid.uuid4().hex[:12]}"
    graph.query(MEM_EPISODE, params={"customer_id": customer_id, "eid": eid, "at": now, "user_text": user_text})
    for f in facts:
        graph.query(MEM_CLOSE_CONFLICT, params={"customer_id": customer_id, "eid": eid, "kind": f.kind,
                                                "topic": f.topic.strip().lower(), "text": f.text, "at": now})
        fid = f"UF-{uuid.uuid4().hex[:12]}"
        emb = [float(x) for x in embeddings.embed_query(f.text)]
        graph.query(MEM_FACT, params={"eid": eid, "fid": fid, "kind": f.kind, "topic": f.topic.strip().lower(),
                                      "text": f.text, "confidence": float(f.confidence), "at": now, "embedding": emb})
        abouts = _ground_abouts(f.about)
        if abouts:
            graph.query(MEM_ABOUT, params={"fid": fid, "abouts": abouts})
    return len(facts)


def forget_customer(customer_id: str) -> int:
    """Quyền được quên (privacy): xoá toàn bộ memory graph của một khách."""
    return get_graph().query(
        "MATCH (:Customer {id: $cid})-[:HAS_EPISODE]->(e:Episode) OPTIONAL MATCH (e)-[:MENTIONS]->(f:UserFact) "
        "DETACH DELETE e, f RETURN count(*) AS n", params={"cid": customer_id})[0]["n"]
