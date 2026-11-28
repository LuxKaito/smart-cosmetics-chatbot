"""Lời giải thích do Gemini viết: chỉ nhận số liệu (không ảnh, không mã khách), lỗi thì trả None để giao diện dùng câu mẫu."""
import json

from chatbot.skin.classify import finalize
from chatbot.skin.explain import MAX_CHARS, SkinExplanation, explain, facts_for

ZONES = {"T": {"label": "dầu", "confidence": "thấp", "shine": 0.07, "basis": "ảnh"},
         "U": {"label": "chưa rõ", "confidence": "thấp", "shine": 0.0, "basis": "ảnh"}}
RESULT = finalize(ZONES, {"oil": "oily", "tight": "normal", "sensitive": "often"}, {"chin": 9, "forehead": 8, "left_cheek": 3},
                  {"redness": {"right_cheek": 0.4, "nose": 0.1}})
ROUTINE = {"am": [{"step": "cleanse", "title": "Làm sạch",
                   "primary": {"product": "Sữa rửa mặt A", "reasons": ["Có Niacinamide"], "product_id": "P1", "sale_price": 1}}],
           "pm": [], "weekly": [], "notes": ["Thử sản phẩm mới trên một vùng da nhỏ."]}


def test_facts_contain_levels_and_routine_but_no_image_or_identity():
    facts = facts_for(RESULT, ROUTINE)
    text = json.dumps(facts, ensure_ascii=False)
    assert facts["loai_da"] == RESULT["display_type"] and facts["routine"][0]["san_pham"] == "Sữa rửa mặt A"
    acne = next(c for c in facts["van_de"] if c["van_de"] == "Mụn trứng cá")
    assert acne["muc_do"] == "vừa" and acne["theo_vung"]["Cằm"] == "vừa"                 # tên vùng tiếng Việt, mức độ chứ không phải số
    assert next(c for c in facts["van_de"] if c["van_de"] == "Đỏ da")["o"] == ["hai má"]
    for forbidden in ("image", "data:", "base64", "KH0", "customer", "analysis_id", "SA-", "P1"):
        assert forbidden not in text


class _Writer:
    def __init__(self, reply=None, error=None):
        self.reply, self.error, self.prompts = reply, error, []

    def __call__(self, messages):
        self.prompts.append(messages[0][1])
        if self.error:
            raise self.error
        return SkinExplanation(text=self.reply)


def test_explain_returns_the_model_text_and_the_prompt_forbids_looking_at_photos():
    writer = _Writer("Da bạn thuộc nhóm da dầu, nhạy cảm. Kết quả chỉ để tham khảo.")
    assert explain(RESULT, ROUTINE, [writer]) == writer.reply
    assert "KHÔNG nhìn thấy ảnh" in writer.prompts[0] and "Sữa rửa mặt A" in writer.prompts[0]


def test_explain_falls_back_to_the_next_model_then_to_none():
    broken, ok = _Writer(error=RuntimeError("503 overloaded")), _Writer("Lời giải thích hợp lệ.")
    assert explain(RESULT, ROUTINE, [broken, ok]) == "Lời giải thích hợp lệ."
    assert explain(RESULT, ROUTINE, [broken, _Writer(error=TimeoutError())]) is None
    assert explain(RESULT, ROUTINE, []) is None


def test_explain_rejects_empty_too_long_or_markdown_answers():
    for bad in ("", "   ", "x" * (MAX_CHARS + 1), "**Loại da:** dầu", "Kết quả:\n- mụn vừa"):
        assert explain(RESULT, ROUTINE, [_Writer(bad)]) is None


def test_explain_gives_up_after_the_overall_deadline_instead_of_keeping_the_customer_waiting():
    import time

    def slow(_messages):
        time.sleep(1.5)
        return SkinExplanation(text="Quá muộn.")

    started = time.perf_counter()
    assert explain(RESULT, ROUTINE, [slow], deadline=0.3) is None
    assert time.perf_counter() - started < 1.0


def test_facts_name_only_the_photos_the_customer_sent():
    from chatbot.skin.explain import facts_for

    facts = facts_for({"capture": {"photos": ["front", "close-1"], "notes": []}, "concerns": []}, None)
    assert facts["anh_da_gui"] == ["nhìn thẳng", "cận da"]
