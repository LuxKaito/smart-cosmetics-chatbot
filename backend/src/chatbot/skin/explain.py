"""Lời giải thích kết quả phân tích da do Gemini viết — CHỈ từ số liệu và câu trả lời, KHÔNG bao giờ từ ảnh.

Gemini nhận một bản tóm tắt dạng JSON (loại da, mức độ từng vấn đề, vùng mặt, các bước routine đã chọn) và viết lại thành vài câu
dễ hiểu. Mọi con số / mức độ đã được tính xong bằng mô hình và luật trước đó; Gemini không được thêm nhận định mới.
Fail-open: lỗi mạng, quá tải, hết hạn mức, câu trả lời sai định dạng -> trả None và giao diện dùng đoạn mẫu `summary`.
"""
from __future__ import annotations

import json
import logging
from concurrent.futures import ThreadPoolExecutor
from concurrent.futures import TimeoutError as FutureTimeout

from pydantic import BaseModel, Field

from chatbot.skin.regions import REGION_LABELS

log = logging.getLogger(__name__)
MAX_CHARS = 900
DEADLINE = 12.0                      # tổng thời gian tối đa khách phải chờ lời giải thích (qua mọi model / mọi key)
_pool = ThreadPoolExecutor(max_workers=2, thread_name_prefix="skin-explain")
TIMEOUT = 12.0                       # Gemini từ chối hạn chờ dưới 10 giây

PROMPT = """Bạn là chuyên viên tư vấn chăm sóc da của cửa hàng mỹ phẩm. Hãy viết lời giải thích kết quả phân tích da cho khách.

DỮ LIỆU (đã được hệ thống đo và tính xong; bạn KHÔNG nhìn thấy ảnh của khách):
{facts}

Yêu cầu:
- Viết 4 đến 6 câu ngắn, tối đa 110 từ, tiếng Việt, xưng "mình", gọi khách là "bạn". Không dùng markdown, không emoji, không gạch đầu dòng.
- Chỉ nói những gì có trong DỮ LIỆU. Không thêm vấn đề da, con số, nguyên nhân hay lời chẩn đoán nào khác. Không nhắc tới ảnh như thể bạn đã xem.
- Nêu loại da, rồi các vấn đề theo mức độ (dùng đúng các từ mức độ trong dữ liệu).
- Nếu "routine" có bước: giải thích ngắn vì sao routine hợp (nhắc tối đa hai sản phẩm, đúng nguyên tên trong dữ liệu). Nếu "routine" rỗng: KHÔNG nhắc tên sản phẩm nào.
- "anh_da_gui" là các ảnh khách ĐÃ gửi; không nói khách đã gửi ảnh nào khác.
- Nếu có "ghi_chu_anh": nói đúng ý đó (ví dụ ảnh chưa đủ chi tiết để đếm mụn); câu "Có đủ 3 ảnh … thì …" là lời gợi ý cho lần
  sau, không phải điều đã có.
- Nếu "nen_gap_bac_si" là true: khuyên khách gặp bác sĩ da liễu.
- Nếu "seo_can_bac_si" là true: nói mỹ phẩm chỉ hỗ trợ làm mờ thâm và sẹo nông, sẹo lõm hay sẹo lồi cần bác sĩ da liễu.
- Câu cuối nhắc rằng kết quả chỉ để tham khảo."""


class SkinExplanation(BaseModel):
    text: str = Field(description="Lời giải thích cho khách, 4-6 câu, tối đa 110 từ, không markdown.")


PHOTO_LABELS = {"front": "nhìn thẳng", "left": "nghiêng trái", "right": "nghiêng phải"}


def facts_for(result: dict, routine: dict | None) -> dict:
    """Bản tóm tắt gửi cho Gemini: chỉ chữ và mức độ, không có ảnh, không có mã khách."""
    concerns = []
    for c in result.get("concerns", []):
        item = {"van_de": c["label"], "muc_do": c["level"], "dua_tren": c.get("basis")}
        if c.get("regions"):
            item["theo_vung"] = {REGION_LABELS.get(r, r): lv for r, lv in c["regions"].items()}
        if c.get("where"):
            item["o"] = c["where"]
        concerns.append(item)
    steps = []
    for part, label in (("am", "sáng"), ("pm", "tối"), ("weekly", "hằng tuần")):
        for s in (routine or {}).get(part, []):
            steps.append({"buoi": label, "buoc": s["title"], "san_pham": s["primary"]["product"],
                          "ly_do": s["primary"].get("reasons", [])})
    zones = result.get("zones", {})
    photos = (result.get("capture") or {}).get("photos", [])
    return {"anh_da_gui": [PHOTO_LABELS.get(p, "cận da") for p in photos], "loai_da": result.get("display_type"),
            "vung_chu_T": {k: zones.get("T", {}).get(k) for k in ("label", "basis")},
            "vung_ma": {k: zones.get("U", {}).get(k) for k in ("label", "basis")},
            "van_de": concerns, "nen_gap_bac_si": bool(result.get("see_doctor")),
            "seo_can_bac_si": bool(result.get("scar_care")), "routine": steps,
            "luu_y": (routine or {}).get("notes", []),
            "ghi_chu_anh": (result.get("capture") or {}).get("notes", [])}


def _writers() -> list:
    from chatbot.core.config import get_settings
    from chatbot.llm.factory import advisor_models, rotation_enabled, structured

    rotate = rotation_enabled(get_settings().features)
    return [structured(SkinExplanation, name, timeout=TIMEOUT, rotate=rotate) for name in advisor_models()]


def explain(result: dict, routine: dict | None, writers: list | None = None, deadline: float = DEADLINE) -> str | None:
    """Đoạn giải thích, hoặc None khi không viết được / quá `deadline` giây (giao diện dùng `summary`)."""
    return write_text(PROMPT.format(facts=json.dumps(facts_for(result, routine), ensure_ascii=False, indent=1)), writers, deadline)


def write_text(prompt: str, writers: list | None = None, deadline: float = DEADLINE) -> str | None:
    """Gemini viết một đoạn ngắn theo `prompt`, hoặc None khi lỗi / sai định dạng / quá `deadline` giây.
    Thử model chính rồi model dự phòng; mỗi lần gọi có hạn chờ riêng, cả quá trình có MỘT hạn chờ chung."""
    future = _pool.submit(_write, prompt, writers)
    try:
        return future.result(timeout=deadline)
    except FutureTimeout:
        log.warning(f"skin explain: quá {deadline:.0f} giây, dùng câu mẫu")
        return None


def _write(prompt: str, writers: list | None) -> str | None:
    try:
        candidates = writers if writers is not None else _writers()
    except Exception as exc:
        log.warning(f"skin explain: không dựng được model ({type(exc).__name__})")
        return None
    for write in candidates:
        try:
            text = (write([("user", prompt)]).text or "").strip()
        except Exception as exc:
            log.warning(f"skin explain: lỗi {type(exc).__name__}, thử model kế tiếp")
            continue
        if text and len(text) <= MAX_CHARS and "**" not in text and "\n- " not in text:
            return text
        log.warning("skin explain: câu trả lời sai định dạng, bỏ qua")
    return None
