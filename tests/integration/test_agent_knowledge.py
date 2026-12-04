"""Agent dựng bằng `build_agent` chạy trên Neo4j / PostgreSQL THẬT nhưng thay LLM bằng model kịch bản -> 0 request Gemini.
Kiểm: prompt theo phiên, tool cá nhân hoá scoped theo khách, guard chống bịa ép gọi retriever hybrid (model embedding thật),
trí nhớ dài hạn (chỉ đọc), tool đơn hàng qua MCP Toolbox.
Chạy:  uv run pytest tests/integration/test_agent_knowledge.py -q
"""
import json
import re
from collections.abc import Callable
from datetime import datetime, timedelta
from typing import Any

import pytest
from langchain_core.language_models.chat_models import BaseChatModel
from langchain_core.messages import AIMessage
from langchain_core.outputs import ChatGeneration, ChatResult
from langgraph.checkpoint.memory import InMemorySaver

from chatbot.agent.builder import build_agent
from chatbot.chat.service import ChatService
from chatbot.core.config import get_settings

CUSTOMER = "KH0169"          # khách có lịch sử mua nhiều đồ chăm sóc da mặt


class ScriptedModel(BaseChatModel):
    """Model giả: mỗi lượt gọi `script(messages)` để lấy AIMessage; ghi lại tool và system prompt nó được thấy."""
    script: Callable[[list], AIMessage]
    seen: list = []

    @property
    def _llm_type(self) -> str:
        return "scripted"

    def bind_tools(self, tools, **kwargs: Any):
        return self.bind(_tool_names=[getattr(t, "name", None) or t.get("name") or t.get("function", {}).get("name") for t in tools])

    def _generate(self, messages, stop=None, run_manager=None, **kwargs: Any) -> ChatResult:
        self.seen.append({"tools": kwargs.get("_tool_names", []), "system": messages[0].content if messages[0].type == "system" else ""})
        return ChatResult(generations=[ChatGeneration(message=self.script(messages))])


def _call(name, args):
    return AIMessage(content="", tool_calls=[{"name": name, "args": args, "id": f"call-{name}", "type": "tool_call"}])


def _service(script, features):
    model = ScriptedModel(script=script, seen=[])
    return model, ChatService(build_agent(model=model, checkpointer=InMemorySaver(), features=features), config_tag="test")


def _payload(text: str) -> dict:
    """JSON dạng dict trong kết quả tool; tool có thể đặt dòng ghi chú (lưu ý khi dùng) phía trước."""
    return json.loads(text[text.index("{"):])


def _price(value) -> str:
    return f"{int(value):,}".replace(",", ".") + "đ"


def test_personal_recommendation_reads_the_logged_in_customers_graph():
    def script(msgs):
        last = msgs[-1]
        if last.type == "human":
            return _call("recommend_for_me", {"category": "Serum"})
        picks = _payload(last.content)["goi_y"][:2]                    # gợi ý vài món, không chỉ một (guard "too_few")
        return AIMessage("Gợi ý cho bạn:\n" + "\n".join(f"- **{p['product']}** giá {_price(p['sale_price'])}" for p in picks))

    model, service = _service(script, set())
    result = service.run_turn("Gợi ý serum cho tôi", CUSTOMER, "t-agent-recommend")
    assert [c["name"] for c in result.tool_calls] == ["recommend_for_me"] and result.tool_calls[0]["args"] == {"category": "Serum"}
    payload = _payload(next(m for m in result.messages if m.type == "tool").content)
    assert set(payload["ho_so_cua_toi"]) == {"inferred_skin_types", "favorite_categories", "favorite_brands"}
    assert 1 <= len(payload["goi_y"]) <= 5 and all("serum" in (r["category"] or "").lower() for r in payload["goi_y"])
    assert payload["goi_y"][0]["product"] in result.answer and len(model.seen) == 2          # không lượt sinh lại nào
    system = model.seen[0]["system"]
    assert "LuxBerry Beauty" in system and f"(mã {CUSTOMER}), ĐÃ có lịch sử mua" in system
    from chatbot.agent.tools import CUSTOMER_TOOLS
    assert sorted(model.seen[0]["tools"]) == sorted(t.name for t in CUSTOMER_TOOLS)


def test_favourite_brand_flag_recommends_only_the_customers_top_brand():
    def script(msgs):
        last = msgs[-1]
        if last.type == "human":
            return _call("recommend_for_me", {"favorite_brand": True})
        payload = _payload(last.content)
        return AIMessage(f"Hãng bạn hay mua nhất là {payload['thuong_hieu_hay_mua_nhat']}: **{payload['goi_y'][0]['product']}** "
                         f"giá {_price(payload['goi_y'][0]['sale_price'])}")

    answers = []
    for n in range(2):          # hai lượt độc lập phải ra cùng một thương hiệu: thứ hạng không phụ thuộc thứ tự database trả về
        _, service = _service(script, set())
        result = service.run_turn("Có sản phẩm nào khác của thương hiệu tôi hay mua nhất không?", CUSTOMER, f"t-agent-top-brand-{n}")
        payload = _payload(next(m for m in result.messages if m.type == "tool").content)
        top = payload["thuong_hieu_hay_mua_nhat"]
        assert top == payload["ho_so_cua_toi"]["favorite_brands"][0]
        assert payload["goi_y"] and all(r["brand"] == top for r in payload["goi_y"])
        answers.append(top)
    assert answers[0] == answers[1]


def test_purchases_in_a_time_window_are_filtered_by_the_tool_not_the_model():
    def script(msgs):
        last = msgs[-1]
        if last.type == "human":
            return _call("get_my_purchases", {"days": 90})
        return AIMessage("Đây là các món bạn mua 3 tháng qua.")

    _, service = _service(script, set())
    result = service.run_turn("3 tháng qua tôi mua gì", CUSTOMER, "t-agent-purchases-window")
    content = next(m for m in result.messages if m.type == "tool").content
    since = (datetime.now(get_settings().booking.tz).date() - timedelta(days=90))
    if content.startswith("Bạn chưa mua"):
        assert f"từ ngày {since:%d/%m/%Y}" in content
    else:
        payload = _payload(content)
        assert payload["tu_ngay"] == f"{since:%d/%m/%Y}"
        assert all(r["last_purchased"] >= since.isoformat() for r in payload["san_pham"])


def test_guest_gets_a_login_hint_from_personal_tools_and_a_guest_prompt():
    def script(msgs):
        last = msgs[-1]
        return _call("get_my_profile", {}) if last.type == "human" else AIMessage(f"TOOL: {last.content}")

    model, service = _service(script, set())
    result = service.run_turn("da tôi thuộc loại da dầu hay khô vậy", None, "t-agent-guest")
    assert "chưa đăng nhập" in result.answer and "khách vãng lai CHƯA ĐĂNG NHẬP" in model.seen[0]["system"]


def test_guest_asking_for_products_and_booking_is_answered_by_the_model_with_the_login_rule_in_its_prompt():
    from chatbot.agent.middleware.booking_login_guard import GUEST_BOOKING_REPLY

    model, service = _service(lambda msgs: AIMessage("Về kem chống nắng, mình sẽ chọn loại hợp ngân sách của bạn."), {"booking"})
    result = service.run_turn("Gợi ý kem chống nắng dưới 300k, với lại shop có đặt lịch soi da không?", None, "t-agent-guest-two")
    assert "KHÔNG trả lời phần lịch hẹn" in model.seen[0]["system"]
    # trợ lý trả lời phần sản phẩm; phần đặt lịch là câu soạn sẵn nối vào cuối, đúng một lần
    assert result.answer == f"Về kem chống nắng, mình sẽ chọn loại hợp ngân sách của bạn.\n\n{GUEST_BOOKING_REPLY}"
    # grounding_guard có thể chèn một lượt tìm sản phẩm thật; câu trả lời chữ vẫn chỉ có một
    assert [m for m in result.messages if m.type == "ai" and not m.tool_calls and m.content] == [result.messages[-1]]


def test_grounding_guard_forces_a_real_semantic_search_when_the_model_invents_products():
    def script(msgs):
        tool = next((m for m in reversed(msgs) if m.type == "tool"), None)
        if tool is None:                                                # bịa sản phẩm + giá khi chưa gọi tool nào
            return AIMessage("Gợi ý **Kem Dưỡng Ẩm Tưởng Tượng Siêu Cấp 50ml** giá 199.000đ")
        names = re.findall(r"Sản phẩm: (.+)", tool.content)[:2]          # câu hỏi chung -> gợi ý vài món (guard "too_few")
        prices = re.findall(r"Giá bán: (\d+)", tool.content)[:2]
        return AIMessage("Bạn tham khảo:\n" + "\n".join(f"- **{n}** giá {_price(p)}" for n, p in zip(names, prices, strict=True)))

    model, service = _service(script, set())
    question = "da mình khô bong tróc, căng rát sau khi rửa mặt"
    result = service.run_turn(question, CUSTOMER, "t-agent-grounding")
    assert result.tool_calls == [{"name": "search_products_semantic", "args": {"query": question, "k": 5}}]
    tool = next(m for m in result.messages if m.type == "tool")
    assert tool.content.startswith(f"(truy vấn: {question})") and tool.content.count("[score=") == 5
    assert "Tưởng Tượng" not in result.answer and "Bạn tham khảo" in result.answer
    assert len(model.seen) == 4                                         # 1 bản bịa + 2 lần nhắc + 1 câu trả lời sau tool


def test_long_term_memory_recall_is_scoped_to_the_customer():
    def script(msgs):
        last = msgs[-1]
        return _call("recall_user_facts", {"query": "dị ứng thành phần"}) if last.type == "human" else AIMessage("đã xem ghi nhớ")

    _, service = _service(script, set())
    guest = service.run_turn("mình từng nói dị ứng gì nhỉ, nhắc lại giúp", None, "t-agent-memory-guest")
    assert "không có trí nhớ dài hạn" in next(m for m in guest.messages if m.type == "tool").content
    mine = next(m for m in service.run_turn("mình từng nói dị ứng gì nhỉ, nhắc lại giúp", CUSTOMER, "t-agent-memory").messages if m.type == "tool")
    assert mine.content.startswith("Chưa có ghi nhớ dài hạn") or set(json.loads(mine.content)) == {"ghi_nho_con_hieu_luc", "di_ung_luon_phai_ton_trong"}


def test_order_tools_reach_postgres_through_the_mcp_toolbox():
    def script(msgs):
        last = msgs[-1]
        return _call("get_my_orders", {"limit": 2}) if last.type == "human" else AIMessage("đã tra đơn")

    model, service = _service(script, {"orders"})
    result = service.run_turn("đơn hàng của tôi đang ở đâu", CUSTOMER, "t-agent-orders")
    assert {"get_my_orders", "get_my_order_detail"} <= set(model.seen[0]["tools"]) and "ĐƠN HÀNG CỦA KHÁCH" in model.seen[0]["system"]
    content = next(m for m in result.messages if m.type == "tool").content
    rows = [json.loads(line) for line in content.splitlines() if line.strip()]         # Toolbox trả mỗi dòng một object JSON
    assert 1 <= len(rows) <= 2 and all(r["order_id"].startswith("DH") for r in rows)


def test_skin_profile_tool_reads_the_saved_analysis_and_invites_when_missing():
    """Khách chưa soi -> has_analysis=false + link /skin; có hồ sơ -> đúng loại da + routine đã lưu."""
    from chatbot.knowledge.client import get_graph
    from chatbot.knowledge.cypher.skin import DELETE_SKIN_ANALYSIS, UPSERT_SKIN_ANALYSIS

    def script(msgs):
        last = msgs[-1]
        if last.type == "human":
            return _call("get_my_skin_profile", {})
        return AIMessage("ok")

    _, service = _service(script, set())
    result = service.run_turn("Kết quả soi da của tôi thế nào?", "KH0009", "t-skin-none")
    payload = _payload(next(m for m in result.messages if m.type == "tool").content)
    assert payload["has_analysis"] is False and payload["phan_tich_da_link"] == "/skin"
    guest = service.run_turn("Phân tích da cho mình với", None, "t-skin-guest")           # khách vãng lai: chỉ tới trang, không đòi đăng nhập
    payload = json.loads(next(m for m in guest.messages if m.type == "tool").content)
    assert payload["logged_in"] is False and payload["phan_tich_da_link"] == "/skin" and "KHÔNG cần đăng nhập" in payload["goi_y"]

    graph = get_graph()
    graph.query(UPSERT_SKIN_ANALYSIS, params={
        "customer_id": "KH0009", "analysis_id": "SA-TEST-000001", "created_at": "2026-11-10T09:00:00+07:00",
        "display_type": "Da hỗn hợp thiên dầu", "skin_types": ["Da dầu/Hỗn hợp dầu", "Da mụn"], "concerns": ["Dấu hiệu mụn (vừa)"],
        "acne_total": 4, "acne_level": "vừa", "summary": "Kết quả tham khảo", "routine": ["Sáng · Làm sạch: X (100.000đ)"], "photo_notes": [], "views": 1,
        "notes": ["Thoa kem chống nắng"]})
    try:
        result = service.run_turn("Kết quả soi da của tôi thế nào?", "KH0009", "t-skin-has")
        payload = _payload(next(m for m in result.messages if m.type == "tool").content)
        assert payload["has_analysis"] is True and payload["skin_types"][0] == "Da dầu/Hỗn hợp dầu"
        assert payload["routine"] == ["Sáng · Làm sạch: X (100.000đ)"] and payload["report_link"].endswith("SA-TEST-000001")
    finally:
        graph.query(DELETE_SKIN_ANALYSIS, params={"analysis_id": "SA-TEST-000001"})


def test_asking_for_other_products_skips_the_ones_already_introduced():
    """Khách hỏi "sản phẩm khác": lọc lại cùng tiêu chí nhưng bỏ các sản phẩm trợ lý đã giới thiệu trong cuộc trò chuyện."""
    from types import SimpleNamespace

    from langchain_core.messages import HumanMessage, ToolMessage

    from chatbot.agent.tools.products import filter_products

    criteria = {"category": "Serum", "benefit": "ẩm", "min_rating": 4, "limit": 3}
    first = filter_products.func(**criteria, runtime=None)
    shown = [r["product"] for r in json.loads(first[first.index("["):])]          # có thể có dòng ghi chú trước JSON
    state = {"messages": [HumanMessage("serum dưỡng ẩm"),
                          AIMessage("", tool_calls=[{"name": "filter_products", "args": criteria, "id": "1"}]),
                          ToolMessage(first, tool_call_id="1"), AIMessage("Gợi ý cho bạn: " + "; ".join(shown)),
                          HumanMessage("3 sản phẩm khác")]}
    more = filter_products.func(**criteria, exclude_shown=True, runtime=SimpleNamespace(state=state))
    others = [r["product"] for r in json.loads(more[more.index("["):])]
    assert len(shown) == 3 and len(others) == 3 and not set(others) & set(shown)


def test_filter_keeps_the_product_type_before_dropping_it_when_nothing_matches_the_benefit():
    from chatbot.agent.tools.products import filter_products

    # công dụng có nhãn ("trắng răng") nhưng không sữa tắm nào mang nhãn đó: giữ loại, bỏ lọc công dụng, có ghi chú
    out = filter_products.func(category="Sữa tắm", benefit="trắng răng", limit=3, runtime=None)
    rows = json.loads(out[out.index("["):])
    assert "giữ loại" in out and rows and all(r["category"] == "Sữa tắm" for r in rows)
    # cách gọi không ứng với nhãn nào: không lọc theo công dụng và nói rõ
    out = filter_products.func(category="Sữa tắm", benefit="zzzq", limit=3, runtime=None)
    rows = json.loads(out[out.index("["):])
    assert "chưa có nhãn công dụng" in out and rows and all(r["category"] == "Sữa tắm" for r in rows)


def test_cheaper_alternatives_are_all_below_the_reference_price():
    from chatbot.agent.tools.products import find_similar_products

    out = _payload(find_similar_products.func(name="Cerave Developed With Dermatologists Foaming Cleanser", cheaper=True))
    ref = out["reference"]["sale_price"]
    assert out["similar"] and all(r["sale_price"] < ref for r in out["similar"])
    # giá sản phẩm gốc không nằm trên dòng gợi ý; mỗi gợi ý mang giá gốc của chính nó
    assert all("reference_price" not in r and "original_price" in r for r in out["similar"])


def test_size_filter_finds_boxes_of_ten_masks():
    from chatbot.agent.tools.products import filter_products

    out = filter_products.func(category="Mặt nạ", size="10 miếng", limit=5, runtime=None)
    rows = json.loads(out[out.index("["):])
    assert len(rows) >= 3 and all("10 miếng" in (r["variant_names"] or "").lower() + (r["volume"] or "").lower() for r in rows)


def test_fading_dark_spots_never_returns_makeup():
    """Nhãn "Mờ thâm" chỉ gắn cho sản phẩm chăm sóc da: kem che khuyết điểm "che quầng thâm" không mang nhãn này."""
    from chatbot.agent.tools.products import filter_products
    from chatbot.knowledge.client import get_graph

    out = filter_products.func(benefit="thâm", limit=10, runtime=None)
    names = [r["product"] for r in json.loads(out[out.index("["):])]
    groups = get_graph().query("MATCH (p:Product)-[:IN_GROUP]->(g) WHERE p.id IN $names RETURN DISTINCT g.id AS g", params={"names": names})
    assert names and "Trang Điểm" not in {r["g"] for r in groups}


def test_benefit_nodes_are_only_the_controlled_labels():
    from chatbot.knowledge.client import get_graph
    from chatbot.seeding.enrich import BENEFIT_TAGS

    nodes = {r["b"] for r in get_graph().query("MATCH (b:Benefit) RETURN b.id AS b")}
    assert nodes and nodes <= set(BENEFIT_TAGS)


def test_asking_for_more_tops_up_with_the_same_product_type_when_strict_criteria_run_dry():
    """Khách xin thêm nhiều lần: không lặp món đã gợi ý; khi món khớp đủ tiêu chí cạn thì bổ sung cùng loại sản phẩm và nói rõ
    món nào khớp đủ. Lật trang tới khi cạn nên không phụ thuộc kho có bao nhiêu món khớp."""
    from types import SimpleNamespace

    from langchain_core.messages import HumanMessage, ToolMessage

    from chatbot.agent.tools.products import filter_products

    criteria = {"category": "Serum", "benefit": "cấp ẩm", "skin_type": "Da nhạy cảm"}
    messages, shown = [HumanMessage("serum cấp ẩm cho da nhạy cảm")], []
    for page in range(20):
        out = filter_products.func(**criteria, limit=5, exclude_shown=True, runtime=SimpleNamespace(state={"messages": messages}))
        rows = json.loads(out[out.index("["):])
        names = [r["product"] for r in rows]
        assert names and not set(names) & set(shown)
        assert all("serum" in r["category"].lower() for r in rows)
        if "khớp đủ tiêu chí" in out:
            break
        shown += names
        messages += [AIMessage("", tool_calls=[{"name": "filter_products", "args": criteria, "id": str(page)}]),
                     ToolMessage(out, tool_call_id=str(page)), AIMessage("Gợi ý cho bạn: " + "; ".join(names)),
                     HumanMessage("5 sản phẩm khác")]
    else:
        pytest.fail("món khớp đủ tiêu chí không cạn sau 20 trang")
    strict = int(re.search(r"\((\d+) món đầu khớp đủ tiêu chí", out).group(1))
    assert len(rows) == 5 and 0 < strict < 5


@pytest.mark.parametrize("typed, part_of_the_real_name", [
    ("cerave foaming cleanser", "Cerave Developed With Dermatologists Foaming Cleanser"),      # thiếu chữ
    ("sua rua mat cosrx low ph", "Cosrx Low pH Good Morning Gel Cleanser"),                    # không dấu
    ("klair supple preperation toner", "Klairs Supple Preparation"),                           # sai chính tả
    ("kem chống nắng make prem no sebum", "Make P:rem UV Defense Me No Sebum"),                # bỏ dấu ":" trong tên hãng
    ("sữa tắm tesori thanh long", "Tesori D'Oriente Dragon Flower"),                           # đảo thứ tự từ
])
def test_product_details_find_the_product_from_a_partial_unaccented_or_misspelled_name(typed, part_of_the_real_name):
    from chatbot.agent.tools.products import get_product_details

    out = get_product_details.func(typed)
    assert out.startswith("(kho không có sản phẩm tên đúng nguyên văn")                 # model được báo là tên khách gõ chưa khớp
    assert any(part_of_the_real_name in row["product"] for row in json.loads(out[out.index("["):]))


@pytest.mark.parametrize("typed", ["kem dưỡng laneige water bank", "the ordinary niacinamide", "sua rua mat inisfree"])
def test_a_brand_the_shop_does_not_sell_is_not_matched_to_some_other_product(typed):
    from chatbot.agent.tools.products import get_product_details

    assert get_product_details.func(typed).startswith("Không tìm thấy sản phẩm")


def test_similar_products_accept_a_partial_name_of_the_reference_product():
    from chatbot.agent.tools.products import find_similar_products

    out = _payload(find_similar_products.func("cerave foaming cleanser"))
    assert "Foaming Cleanser" in out["reference"]["product"] and out["similar"]


def test_a_category_word_that_differs_from_the_listed_name_still_finds_the_product():
    from chatbot.knowledge.entity_resolution import product_names_like

    # khách gọi "sữa rửa mặt", tên trong kho là "Kem Rửa Mặt ..."; "kem chống nắng anessa" -> sản phẩm Anessa thuộc loại kem chống nắng
    assert product_names_like("sữa rửa mặt hada labo advanced nourish hyaluronic") == [
        "Kem Rửa Mặt Sạch Sâu Dưỡng Ẩm Hada Labo Advanced Nourish Hyaluronic Acid Cleanser"]
    assert all("Anessa" in name for name in product_names_like("kem chống nắng anessa")) and product_names_like("kem chống nắng anessa")
    assert product_names_like("serum cerave") == []                    # hãng có bán nhưng không có serum: không trả sản phẩm loại khác


def test_scar_questions_filter_by_the_scar_label_and_say_cosmetics_only_help():
    from chatbot.agent.tools.products import SCAR_NOTE, SCAR_QUERY, filter_products

    out = filter_products.func(benefit="làm đầy sẹo lõm", limit=5, runtime=None)
    rows = json.loads(out[out.index("["):])
    assert SCAR_NOTE in out and rows and all("Mờ sẹo" in r["benefits"] for r in rows)
    assert SCAR_NOTE not in filter_products.func(benefit="mờ thâm", limit=3, runtime=None)
    assert SCAR_QUERY.search("kem tri seo ro") and SCAR_QUERY.search("Sẹo lõm dùng gì") and not SCAR_QUERY.search("tối ưu seo website")


def test_a_scar_question_gets_the_label_hint_and_the_tool_note_all_the_way_through_the_agent():
    from chatbot.agent.tools.products import SCAR_NOTE

    def script(msgs):
        last = msgs[-1]
        if last.type == "human":
            return _call("filter_products", {"benefit": "mờ sẹo", "limit": 3})
        rows = json.loads(last.content[last.content.index("["):])
        return AIMessage("Các sản phẩm hỗ trợ làm mờ sẹo:\n" + "\n".join(f"- **{r['product']}** giá {_price(r['sale_price'])}" for r in rows)
                         + "\nMỹ phẩm chỉ hỗ trợ làm mờ; sẹo lõm hay sẹo lồi bạn nên gặp bác sĩ da liễu.")

    model, service = _service(script, set())
    result = service.run_turn("shop có kem nào trị sẹo rỗ không", None, "t-agent-scar")
    tool_output = next(m for m in result.messages if m.type == "tool").content
    assert "KHÁCH HỎI VỀ SẸO" in model.seen[0]["system"] and SCAR_NOTE in tool_output
    assert all("Mờ sẹo" in r["benefits"] for r in json.loads(tool_output[tool_output.index("["):]))
    assert "bác sĩ da liễu" in result.answer and len(model.seen) == 2                 # không lớp luật nào bắt viết lại
    model, service = _service(lambda msgs: AIMessage("Dạ bạn cần mình tư vấn gì ạ?"), set())
    service.run_turn("serum mờ thâm cho da dầu", None, "t-agent-no-scar")
    assert "KHÁCH HỎI VỀ SẸO" not in model.seen[0]["system"]


def _asked(text: str):
    from types import SimpleNamespace

    from langchain_core.messages import HumanMessage

    return SimpleNamespace(state={"messages": [HumanMessage(text)]}, context=SimpleNamespace(customer_id=None))


def _highlights(names: list[str]) -> dict[str, str]:
    import psycopg

    with psycopg.connect(get_settings().postgres_uri) as pg:
        rows = pg.execute("SELECT product_name_vn, highlights FROM products WHERE product_name_vn = ANY(%s)", (names,)).fetchall()
    return {n: f"{n} | {h or ''}".lower() for n, h in rows}


def test_a_narrow_need_returns_only_products_that_name_it():
    """ "nám" nằm trong nhãn rộng Mờ thâm: chỉ lấy sản phẩm có nêu nám / tàn nhang, kể cả khi model quên truyền công dụng."""
    from chatbot.agent.tools.products import filter_products

    for args, said in (({"category": "Serum", "benefit": "nám"}, "serum trị nám"),
                       ({"category": "Kem dưỡng", "sort_by": "price_asc"}, "kem trị nám rẻ nhất")):
        out = filter_products.func(**args, limit=5, runtime=_asked(said))
        rows = json.loads(out[out.index("["):])
        text = _highlights([r["product"] for r in rows])
        assert "có nêu 'nám'" in out and rows and all(re.search(r"\bnám\b|tàn nhang", text[r["product"]]) for r in rows)
    prices = [r["sale_price"] for r in rows]
    assert prices == sorted(prices)                       # cách xếp khách xin vẫn được giữ


def test_a_narrow_need_drops_a_wrongly_guessed_product_type_before_dropping_the_need():
    from chatbot.agent.tools.products import filter_products

    out = filter_products.func(category="Kem chống nắng", benefit="mụn lưng", limit=5, runtime=_asked("trị mụn lưng"))
    rows = json.loads(out[out.index("["):])
    assert "đã bỏ lọc loại sản phẩm" in out and rows and all(r["category"] != "Kem chống nắng" for r in rows)


def test_a_benefit_without_a_label_filters_by_the_customers_own_words():
    from chatbot.agent.tools.products import filter_products

    out = filter_products.func(category="Kem đánh răng", benefit="nướu", limit=5, runtime=_asked("kem đánh răng bảo vệ nướu"))
    rows = json.loads(out[out.index("["):])
    text = _highlights([r["product"] for r in rows])
    assert "có nêu 'nướu'" in out and rows and all("nướu" in text[r["product"]] for r in rows)


def test_a_benefit_the_model_left_out_still_puts_matching_products_first():
    """Model không truyền benefit: nhãn ứng với lời khách được xếp trước (không lọc), cách xếp khách xin vẫn giữ."""
    from chatbot.agent.tools.products import filter_products

    args = {"category": "Dầu gội", "sort_by": "buyers", "limit": 5}
    plain = json.loads((o := filter_products.func(**args, runtime=_asked("dầu gội nào bán chạy nhất")))[o.index("["):])
    asked = json.loads((o := filter_products.func(**args, runtime=_asked("dầu gội trị gàu bán chạy nhất")))[o.index("["):])
    assert all("Giảm gàu" in r["benefits"] for r in asked) and not all("Giảm gàu" in r["benefits"] for r in plain)
    assert [r["buyers"] for r in asked] == sorted((r["buyers"] for r in asked), reverse=True)


def test_semantic_search_for_a_narrow_need_stays_within_products_that_name_it():
    from chatbot.agent.tools.products import search_products_semantic

    out = search_products_semantic.func(query="mình bị mụn lưng", runtime=_asked("mình bị mụn lưng, có sản phẩm nào trị không"))
    names = re.findall(r"^Sản phẩm: (.+)$", out, flags=re.MULTILINE)
    text = _highlights(names)
    assert "có nêu 'mụn lưng'" in out and names and all(re.search(r"mụn (?:ở )?lưng|mụn cơ thể|mụn ngực", text[n]) for n in names)
    plain = search_products_semantic.func(query="da khô bong tróc", runtime=_asked("da khô bong tróc"))
    assert "có nêu" not in plain and "Sản phẩm:" in plain


def test_the_customers_own_words_still_count_when_the_model_only_passes_the_broad_label():
    from chatbot.agent.tools.products import SCAR_NOTE, filter_products

    def rows_of(said: str, **args):
        out = filter_products.func(**args, runtime=_asked(said))
        return out, json.loads(out[out.index("["):])

    # "quầng thâm" bị model rút gọn thành "thâm": vẫn chỉ lấy kem mắt có nêu quầng thâm
    out, rows = rows_of("Kem mắt nào giảm quầng thâm?", category="Kem mắt", benefit="thâm")
    text = _highlights([r["product"] for r in rows])
    assert "có nêu 'quầng thâm'" in out and rows and all(re.search("quầng thâm|thâm mắt", text[r["product"]]) for r in rows)
    # khách hỏi sẹo, model truyền "thâm": lọc theo nhãn sẹo và kèm lời nhắc về giới hạn của mỹ phẩm
    out, rows = rows_of("Serum nào hỗ trợ mờ sẹo thâm sau mụn?", category="Serum", benefit="thâm")
    assert SCAR_NOTE in out and rows and all("Mờ sẹo" in r["benefits"] for r in rows)
    # model đã truyền một công dụng khác thì giữ công dụng đó
    out, rows = rows_of("serum cấp ẩm, da mình hay bị mụn ẩn", category="Serum", benefit="cấp ẩm", limit=4)
    assert "có nêu" not in out and rows and all("Dưỡng ẩm" in r["benefits"] for r in rows)
    # nhu cầu chỉ có trong câu khách không làm đổi loại sản phẩm khách xin
    out, rows = rows_of("da mình hay nổi mụn ẩn, tư vấn giúp kem chống nắng", category="Kem chống nắng", limit=4)
    assert rows and all(r["category"] == "Kem chống nắng" for r in rows)


def test_filtered_products_carry_their_own_skin_types_and_highlights():
    """Toner không cồn cho da nhạy cảm: mỗi hàng có loại da của chính sản phẩm; `highlights` thô được thay bằng
    `benefit_highlights` (chỉ các ý khớp nhãn công dụng, có thể không có) đã cắt gọn. Mục "lưu ý khi dùng" do model tự soạn đã
    bỏ: thông tin dưới tên sản phẩm do code điền từ dữ liệu (product_blocks)."""
    from chatbot.agent.tools._notes import BENEFIT_WIDTH, MAX_BENEFIT_LINES
    from chatbot.agent.tools.products import filter_products

    out = filter_products.func(category="Toner", skin_type="Da nhạy cảm", without=["cồn"], runtime=_asked("Toner không chứa cồn cho da nhạy cảm"))
    rows = json.loads(out[out.index("["):])
    assert rows and all(r["skin_types"] for r in rows) and not any("highlights" in r for r in rows)
    picked = [r.get("benefit_highlights", []) for r in rows]
    assert all(len(p) <= MAX_BENEFIT_LINES and all(len(h) <= BENEFIT_WIDTH + 1 for h in p) for p in picked)
    assert "LƯU Ý KHI DÙNG" not in out[:out.index("[")]


def test_hair_and_body_products_with_acids_get_no_face_care_note():
    from chatbot.agent.tools.products import filter_products

    out = filter_products.func(category="Dầu gội", ingredients=["Salicylic"], runtime=_asked("dầu gội có salicylic acid"))
    assert out.lstrip().startswith("[") or "LƯU Ý KHI DÙNG" not in out
    assert json.loads(out[out.index("["):])


def test_semantic_search_result_blocks_stay_well_formed():
    from chatbot.agent.middleware.evaluator import split_results
    from chatbot.agent.tools.products import search_products_semantic

    out = search_products_semantic.func(query="trị thâm mụn", runtime=_asked("có sp nào trị thâm mụn ko shop"))
    head, items = split_results(out)
    assert len(items) >= 2 and all(item.lstrip().startswith("[score=") for item in items)
    assert "LƯU Ý KHI DÙNG" not in head and "[" not in head


def test_similar_products_pick_the_reference_the_customer_named_when_several_share_the_name():
    """Khách hỏi serum, model truyền tên thiếu chữ "serum": sản phẩm gốc phải là serum, không phải nước tẩy trang cùng dòng."""
    from chatbot.agent.tools.products import find_similar_products

    asked = "có cái nào giống serum md care nmf prebiotics mà rẻ hơn ko shop"
    out = _payload(find_similar_products.func(name="MD Care NMF Prebiotics", cheaper=True, runtime=_asked(asked)))
    assert "serum" in out["reference"]["product"].lower() and out["similar"]
    plain = _payload(find_similar_products.func(name="MD Care NMF Prebiotics"))               # không có câu khách: giữ cách chọn cũ
    assert plain["reference"]["product"]

