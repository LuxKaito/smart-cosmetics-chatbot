"""Routine sáng / tối / hằng tuần theo kết quả soi da — mỗi bước một sản phẩm chính + một lựa chọn khác, kèm lý do.

Kiến thức miền (vấn đề da -> hoạt chất / công dụng nên có, hoạt chất nên tránh, các cặp không dùng chung một buổi) là bảng
cố định ở đây; còn SẢN PHẨM và LÝ DO đều lấy từ knowledge graph (`SKIN_STEP_CANDIDATES`).
"""
from __future__ import annotations

from chatbot.knowledge.cypher.skin import SKIN_STEP_CANDIDATES

TARGETS = {
    "acne": {"actives": ["Salicylic Acid (BHA)", "Niacinamide", "Tea Tree", "Azelaic Acid", "Zinc PCA", "Centella Asiatica"],
             "benefits": ["Giảm mụn", "Kiềm dầu"]},
    "oil": {"actives": ["Niacinamide", "Zinc PCA", "Salicylic Acid (BHA)", "Green Tea"],
            "benefits": ["Kiềm dầu", "Se khít lỗ chân lông"]},
    "dry": {"actives": ["Hyaluronic Acid", "Ceramide", "Squalane", "Panthenol (Vitamin B5)"],
            "benefits": ["Dưỡng ẩm", "Phục hồi da"]},
    "sensitive": {"actives": ["Centella Asiatica", "Panthenol (Vitamin B5)", "Allantoin", "Ceramide"],
                  "benefits": ["Làm dịu da", "Phục hồi da"]},
    "reactive": {"actives": ["Centella Asiatica", "Panthenol (Vitamin B5)"], "benefits": ["Làm dịu da"]},
    "wrinkle": {"actives": ["Retinol", "Peptide", "Adenosine", "Vitamin C", "Collagen", "Hyaluronic Acid"],
                "benefits": ["Chống lão hoá"]},
    "redness": {"actives": ["Centella Asiatica", "Panthenol (Vitamin B5)", "Allantoin", "Niacinamide"],
                "benefits": ["Làm dịu da", "Phục hồi da"]},
    "post_acne": {"actives": ["Niacinamide", "Vitamin C", "Azelaic Acid", "Centella Asiatica"], "benefits": ["Mờ thâm", "Mờ sẹo"]},
}
POST_ACNE_NOTE = ("Thâm và sẹo sau mụn: thoa kem chống nắng SPF từ 30 mỗi sáng để vết thâm không đậm thêm; sản phẩm chỉ hỗ trợ làm mờ, "
                  "sẹo lõm hay sẹo lồi cần bác sĩ da liễu.")
BASELINE = {"actives": ["Hyaluronic Acid", "Niacinamide", "Panthenol (Vitamin B5)"], "benefits": ["Dưỡng ẩm", "Làm sạch"]}
AVOID_FOR_SENSITIVE = ["Retinol", "AHA"]
REPAIR_ACTIVES = ["Ceramide", "Hyaluronic Acid", "Panthenol (Vitamin B5)", "Centella Asiatica", "Peptide"]
ANTI_AGE_ACTIVES = ["Retinol", "Peptide", "Adenosine"]

# (mã bước, tên hiển thị, các loại sản phẩm, hoạt chất ưu tiên riêng của bước)
AM = [("cleanse", "Làm sạch", ["Sữa rửa mặt"], []),
      ("tone", "Cân bằng da", ["Toner / Nước cân bằng", "Lotion / Nước dưỡng"], []),
      ("treat_am", "Đặc trị buổi sáng", ["Serum / Tinh chất"], ["Vitamin C", "Niacinamide"]),
      ("moisturize", "Dưỡng ẩm", ["Kem dưỡng da mặt"], []),
      ("sunscreen", "Chống nắng", ["Kem chống nắng"], [])]
PM = [("remove", "Tẩy trang", ["Tẩy trang"], []),
      ("cleanse", "Làm sạch", ["Sữa rửa mặt"], []),
      ("tone", "Cân bằng da", ["Toner / Nước cân bằng", "Lotion / Nước dưỡng"], []),
      ("treat_pm", "Đặc trị buổi tối", ["Serum / Tinh chất", "Trị mụn / Miếng dán mụn"],
       ["Salicylic Acid (BHA)", "Azelaic Acid", "Retinol"]),
      ("moisturize", "Dưỡng ẩm", ["Kem dưỡng da mặt"], [])]
WEEKLY = [("exfoliate", "Tẩy tế bào chết (1–2 lần/tuần)", ["Tẩy tế bào chết da mặt"], ["AHA", "Salicylic Acid (BHA)", "PHA"]),
          ("mask", "Mặt nạ (1–2 lần/tuần)", ["Mặt nạ"], [])]

# Acid / Retinol chỉ ở bước đặc trị buổi tối và tẩy tế bào chết hằng tuần (bước rửa trôi được phép) -> tránh "tẩy quá tay"
STRONG_ACTIVES = ["Salicylic Acid (BHA)", "AHA", "PHA", "Retinol"]
ACID_STEPS = {"cleanse", "remove", "treat_pm", "exfoliate"}

# AHA và retinoid làm da nhạy nắng hơn (FDA; AAD); BHA: FDA khuyên chống nắng để phòng ngừa. Vitamin C không thuộc nhóm này
# (các nguồn da liễu mô tả nó hỗ trợ bảo vệ da trước tia UV).
PHOTOSENSITIZING = {"Retinol", "AHA", "Salicylic Acid (BHA)"}
# Sản phẩm thiếu node thành phần vẫn lọt bộ lọc theo thành phần, nên hoạt chất mạnh còn bị loại theo TÊN sản phẩm. Từ viết tắt
# AHA / BHA / PHA chỉ khớp chữ in hoa nguyên từ ("Pha" tiếng Việt không bị tính).
NAME_WORDS = {"Retinol": ["retinol", "retinal", "retinoid", "retinyl"], "Salicylic Acid (BHA)": ["salicylic"],
              "AHA": ["glycolic", "lactic", "mandelic"], "PHA": ["gluconolactone", "lactobionic"]}
NAME_ACRONYMS = {"Salicylic Acid (BHA)": "BHA", "AHA": "AHA", "PHA": "PHA"}


def avoid_name_patterns(avoid: list[str] | tuple | set) -> list[str]:
    """Biểu thức chính quy (khớp cả tên) cho các hoạt chất trong `avoid` có từ khoá nhận ra được trong tên sản phẩm."""
    words = [w for a in avoid for w in NAME_WORDS.get(a, [])]
    acronyms = [NAME_ACRONYMS[a] for a in avoid if a in NAME_ACRONYMS]
    out = []
    if words:
        out.append(f"(?is).*\\b({'|'.join(words)})\\b.*")
    if acronyms:
        out.append(f"(?s).*\\b({'|'.join(acronyms)})\\b.*")
    return out


CONFLICTS = [({"Retinol"}, {"AHA", "Salicylic Acid (BHA)"},
              "Retinol và AHA/BHA dễ gây kích ứng khi dùng cùng buổi — dùng xen kẽ mỗi tối một loại."),
             ({"Retinol"}, {"Vitamin C"}, "Vitamin C dùng buổi sáng, Retinol dùng buổi tối.")]


def routine_concerns(result: dict) -> list[str]:
    """Mã vấn đề da đưa vào routine: các vấn đề của kết quả, thêm `post_acne` khi ảnh có nhiều vết sẹo rõ (`scar_care`)."""
    return [c["id"] for c in result["concerns"]] + (["post_acne"] if result.get("scar_care") else [])


def _targets(concerns: list[str]) -> tuple[list[str], list[str]]:
    actives, benefits = [], []
    for c in concerns or ["baseline"]:
        t = TARGETS.get(c, BASELINE)
        actives += [a for a in t["actives"] if a not in actives]
        benefits += [b for b in t["benefits"] if b not in benefits]
    return actives, benefits


def _reason(row: dict) -> list[str]:
    actives = list(dict.fromkeys([*row.get("hit_bonus", []), *row["hit_actives"]]))
    out = [f"Có {a}" for a in actives[:2]]
    out += [f"Công dụng: {b.lower()}" for b in row["hit_benefits"][:2]]
    out += [f"Hợp {s.split('/')[0].lower()}" for s in row["hit_skin"][:1]]
    return out[:4] or ["Hợp mọi loại da"]


def build_skin_routine(graph, skin_types: list[str], concerns: list[str], max_price: int | None = None,
                       avoid_ingredients: list[str] | tuple = (), exclude_products: list[str] | tuple = ()) -> dict:
    """{am, pm, weekly: [{step, title, primary, alternative}], notes: [...], avoided: [...]} — sản phẩm là dict (id, tên, giá...).

    `avoid_ingredients`: thành phần khách đã báo dị ứng — bị loại ở MỌI bước (kể cả bước rửa trôi). Khi có dị ứng, chỉ chọn sản
    phẩm ĐÃ BIẾT bảng thành phần (sản phẩm không có bảng thành phần sẽ lọt qua bộ lọc một cách vô nghĩa) và KHÔNG nới điều
    kiện khi thiếu ứng viên: thà thiếu một bước còn hơn gợi ý thứ chưa kiểm được. `exclude_products`: mã sản phẩm khách báo không hợp."""
    sensitive = "sensitive" in concerns
    allergies = list(dict.fromkeys(avoid_ingredients))
    avoid = AVOID_FOR_SENSITIVE if sensitive else []
    actives, benefits = _targets(concerns)
    actives = [a for a in actives if a not in allergies]
    cache: dict[str, list[dict]] = {}

    used: list[str] = []

    def candidates(step: str, categories: list[str], extra: list[str]) -> list[dict]:
        key = f"{step}|{','.join(categories)}"
        if key not in cache:
            step_avoid = sorted({*(avoid if step in ACID_STEPS else {*avoid, *STRONG_ACTIVES}), *allergies})
            params = {"categories": categories, "skin_types": skin_types, "bonus": extra,
                      "actives": [a for a in actives if a not in step_avoid], "benefits": benefits, "avoid": step_avoid,
                      "avoid_names": avoid_name_patterns(step_avoid),
                      "max_price": max_price, "require_known": sensitive or bool(allergies), "limit": 6,
                      "exclude": [*exclude_products, *(used if step.startswith("treat") else [])]}
            rows = graph.query(SKIN_STEP_CANDIDATES, params=params)
            if not rows and sensitive and not allergies:    # quá ít sản phẩm có bảng thành phần -> nới điều kiện "đã biết"
                rows = graph.query(SKIN_STEP_CANDIDATES, params={**params, "require_known": False})
            cache[key] = rows
        return cache[key]

    def plan(steps) -> list[dict]:
        out = []
        for step, title, categories, extra in steps:
            if step == "exfoliate" and sensitive:
                continue                                # da nhạy cảm: bỏ tẩy tế bào chết khỏi gợi ý mặc định
            if step == "treat_pm" and not {"acne", "oil"} & set(concerns):
                # không mụn / dầu -> đặc trị tối là chống lão hoá (khi có nếp nhăn) hoặc phục hồi, không cần acid
                extra = ANTI_AGE_ACTIVES if "wrinkle" in concerns else REPAIR_ACTIVES
            extra = [a for a in extra if a not in avoid and a not in allergies]
            rows = candidates(step, categories, extra)
            if not rows:
                continue
            primary = rows[0]
            used.append(primary["product_id"])
            alternative = next((r for r in rows[1:] if r["brand"] != primary["brand"]), rows[1] if len(rows) > 1 else None)
            out.append({"step": step, "title": title,
                        "primary": {**primary, "reasons": _reason(primary)},
                        "alternative": {**alternative, "reasons": _reason(alternative)} if alternative else None})
        return out

    routine = {"am": plan(AM), "pm": plan(PM), "weekly": plan(WEEKLY)}
    routine["notes"] = routine_notes(routine, concerns)
    routine["avoided"] = allergies
    return routine


def _actives_of(steps: list[dict]) -> set[str]:
    return {a for s in steps for a in (s["primary"].get("ingredients") or [])}


def routine_notes(routine: dict, concerns: list[str] | tuple = ()) -> list[str]:
    """Lưu ý dùng an toàn: cặp hoạt chất không dùng chung buổi, chống nắng khi có hoạt chất tăng nhạy nắng, giới hạn của mỹ phẩm
    với sẹo."""
    notes = [POST_ACNE_NOTE] if "post_acne" in concerns else []
    pm, am, weekly = _actives_of(routine["pm"]), _actives_of(routine["am"]), _actives_of(routine["weekly"])
    for left, right, text in CONFLICTS:
        if (left & pm and right & pm) or (left & pm and right & am and "Vitamin C" in right):
            notes.append(text)
    if "Retinol" in pm and weekly & {"AHA", "Salicylic Acid (BHA)"}:
        notes.append("Hôm tẩy tế bào chết thì bỏ bước Retinol buổi tối.")
    if (am | pm | weekly) & PHOTOSENSITIZING:
        notes.append("Routine có hoạt chất làm da nhạy nắng hơn — bắt buộc thoa kem chống nắng mỗi sáng và thoa lại khi ra nắng.")
    notes.append("Thử sản phẩm mới trên một vùng da nhỏ (mặt trong cổ tay hoặc khuỷu tay) trước khi dùng toàn mặt; thêm từng sản phẩm một.")
    return notes
