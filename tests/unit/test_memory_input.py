"""Trí nhớ dài hạn chỉ được trích từ lời KHÁCH: câu trả lời của trợ lý (mô tả sản phẩm, loại da theo phân tích) không phải điều
khách tự kể."""
from chatbot.chat.service import _remember
from chatbot.memory import writer


def test_the_chat_service_hands_only_the_customers_message_to_the_memory_writer():
    calls = []
    _remember(lambda customer_id, text: calls.append((customer_id, text)) or 0, "KH0007",
              "Gợi ý vài món skincare cho mình")
    assert calls == [("KH0007", "Gợi ý vài món skincare cho mình")]


def test_the_extractor_never_sees_the_assistants_answer(monkeypatch):
    seen = []
    monkeypatch.setattr(writer, "_extract", lambda messages: seen.extend(messages) or writer.MemExtraction(facts=[]))
    assert writer.write_memory("KH0007", "Gợi ý vài món skincare cho mình") == 0
    sent = " ".join(text for _, text in seen)
    assert "Gợi ý vài món skincare cho mình" in sent and "TRỢ LÝ" not in sent
