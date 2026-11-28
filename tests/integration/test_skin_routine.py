"""Routine theo kết quả soi da trên knowledge graph THẬT (Neo4j phải đang chạy với dữ liệu Lâm Thảo)."""
from chatbot.knowledge.client import get_graph
from chatbot.skin.routine import build_skin_routine, routine_notes

OILY, SENSITIVE, ACNE = "Da dầu/Hỗn hợp dầu", "Da nhạy cảm", "Da mụn"


def _products(routine):
    return [s["primary"] for part in ("am", "pm", "weekly") for s in routine[part]]


def test_oily_acne_routine_targets_acne_actives_and_is_in_stock():
    graph = get_graph()
    r = build_skin_routine(graph, [OILY, ACNE], ["acne", "oil"])
    steps = {s["step"] for s in r["am"]} | {s["step"] for s in r["pm"]}
    assert {"cleanse", "moisturize", "sunscreen", "treat_pm"} <= steps
    treat = next(s for s in r["pm"] if s["step"] == "treat_pm")["primary"]
    assert set(treat["hit_actives"]) & {"Salicylic Acid (BHA)", "Niacinamide", "Azelaic Acid", "Tea Tree", "Zinc PCA"}
    ids = [p["product_id"] for p in _products(r)]
    rows = graph.query("MATCH (p:Product) WHERE p.product_id IN $ids RETURN p.in_stock AS s", params={"ids": ids})
    assert rows and all(row["s"] is not False for row in rows)
    assert all(p["reasons"] for p in _products(r))


def test_sensitive_routine_avoids_retinol_and_aha_and_skips_exfoliation():
    r = build_skin_routine(get_graph(), ["Da thường/Mọi loại da", SENSITIVE], ["sensitive"])
    for p in _products(r):
        assert not {"Retinol", "AHA"} & set(p.get("ingredients") or []), p["product"]
    assert all(s["step"] != "exfoliate" for s in r["weekly"])


def test_budget_is_respected():
    r = build_skin_routine(get_graph(), [OILY], ["oil"], max_price=200_000)
    assert all(p["sale_price"] <= 200_000 for p in _products(r))


def test_notes_flag_retinol_with_acids_in_the_same_evening():
    def step(ing):
        return {"primary": {"ingredients": ing}}
    notes = routine_notes({"am": [], "pm": [step(["Retinol"]), step(["AHA"])], "weekly": []})
    assert any("xen kẽ" in n for n in notes) and any("chống nắng" in n for n in notes)


def test_evening_treatment_uses_repair_actives_when_there_is_no_acne_or_oil():
    r = build_skin_routine(get_graph(), ["Da khô/Hỗn hợp khô"], ["dry"])
    treat = next((s for s in r["pm"] if s["step"] == "treat_pm"), None)
    assert treat is not None
    assert not {"Salicylic Acid (BHA)", "AHA", "Retinol"} & set(treat["primary"]["ingredients"] or [])


def test_post_acne_marks_get_their_own_target_and_a_note_about_what_cosmetics_cannot_do():
    from chatbot.skin.routine import POST_ACNE_NOTE, routine_concerns

    result = {"concerns": [{"id": "acne"}, {"id": "scar"}], "scar_care": True}
    assert routine_concerns(result) == ["acne", "scar", "post_acne"]
    assert routine_concerns({**result, "scar_care": False}) == ["acne", "scar"]      # vài khung sẹo lẻ không đổi routine
    r = build_skin_routine(get_graph(), [OILY], routine_concerns(result))
    assert POST_ACNE_NOTE in r["notes"] and any({"Mờ thâm", "Mờ sẹo"} & set(p["hit_benefits"]) for p in _products(r))
    assert POST_ACNE_NOTE not in build_skin_routine(get_graph(), [OILY], ["acne"])["notes"]
