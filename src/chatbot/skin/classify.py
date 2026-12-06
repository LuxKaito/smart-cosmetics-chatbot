"""Từ số đo trên ảnh + câu trả lời của khách -> loại da theo vùng, loại da tổng hợp, vấn đề da, lời giải thích.

Nguyên tắc (xem plan): ảnh chỉ đo được ĐỘ BÓNG DẦU (vùng chữ T so với chữ U) và DẤU HIỆU MỤN. Độ khô và độ nhạy cảm
KHÔNG nhìn ra từ một tấm ảnh -> luôn hỏi. Ảnh không bao giờ cho độ tin cậy "cao"; câu trả lời của khách ghi đè ảnh.
Loại da trả về luôn thuộc 5 giá trị `SkinType` của knowledge graph.
"""
from __future__ import annotations

from chatbot.skin.quality import ISSUE_LABELS
from chatbot.skin.redness import redness_levels
from chatbot.skin.regions import REGION_LABELS, T_ZONE, U_ZONE
from chatbot.skin.wrinkles import ZONE_LABELS, wrinkle_levels

OILY, DRY, SENSITIVE, ACNE, NORMAL = ("Da dầu/Hỗn hợp dầu", "Da khô/Hỗn hợp khô", "Da nhạy cảm", "Da mụn",
                                      "Da thường/Mọi loại da")

QUESTIONS = {
    "oil": {"text": "Khoảng 2–3 giờ sau khi rửa mặt, vùng trán và mũi của bạn thường thế nào?",
            "options": [("oily", "Bóng dầu rõ"), ("slight", "Hơi bóng"), ("none", "Không bóng")]},
    "tight": {"text": "Ngay sau khi rửa mặt (chưa thoa gì), vùng má của bạn cảm thấy thế nào?",
              "options": [("dry", "Căng, khô, có lúc bong tróc"), ("normal", "Bình thường, dễ chịu"), ("oily", "Vẫn hơi nhờn")]},
    "sensitive": {"text": "Da bạn có hay đỏ, rát hoặc ngứa khi dùng sản phẩm mới, khi nắng nóng không?",
                  "options": [("often", "Thường xuyên"), ("sometimes", "Thỉnh thoảng"), ("rarely", "Hiếm khi")]},
}

STRONG_T, WEAK_T, U_OILY = 0.06, 0.025, 0.04

# Mức độ mụn trứng cá theo QĐ 75/QĐ-BYT 2015 chấm trên số tổn thương từng loại (`byt_level`). ACNE_CUTS chỉ dùng cho lần phân
# tích không tách loại: ngưỡng tổn thương viêm 15 / 50 của QĐ 75 quy về số nốt đếm được (x 1,1) -> 14 / 46. Dưới ACNE_FROM tổn
# thương coi như "không thấy rõ".
ACNE_FROM = 3
LEVELS = ("không thấy rõ", "nhẹ", "vừa", "nặng")
ACNE_CUTS = (14, 46)                      # < 14: nhẹ · < 46: vừa · còn lại: nặng
REGION_CUTS = (2, 5, 16)                  # mỗi vùng mặt: < 2 không rõ · < 5 ít · < 16 vừa · còn lại nhiều
# Độ nét của ảnh thẳng (phương sai Laplace trên mặt chuẩn hoá 512 px). Ảnh bị làm mịn làm mô hình mụn bỏ sót nhiều
# (`ml/skin/runs/acne_resolution*.json`): dưới DETAIL_OK vẫn đếm nhưng không khẳng định "không có mụn".
DETAIL_OK = 60.0


def _zone_mean(shine: dict[str, float], names) -> float:
    vals = [shine.get(n, 0.0) for n in names]
    return sum(vals) / len(vals)


def infer_zones(shine: dict[str, float]) -> dict[str, dict]:
    """Suy luận chỉ từ ảnh. T: dầu khi T đủ bóng VÀ bóng hơn hẳn U (ánh sáng chiếu đều thì T và U cùng sáng)."""
    t, u = _zone_mean(shine, T_ZONE), _zone_mean(shine, U_ZONE)
    if t >= STRONG_T and t >= 2 * u:
        tz = {"label": "dầu", "confidence": "trung bình"}
    elif t >= WEAK_T and t >= 2 * u:
        tz = {"label": "dầu", "confidence": "thấp"}
    else:
        tz = {"label": "chưa rõ", "confidence": "thấp"}
    uz = {"label": "dầu", "confidence": "thấp"} if u >= U_OILY else {"label": "chưa rõ", "confidence": "thấp"}
    return {"T": {**tz, "shine": round(t, 4), "basis": "ảnh"}, "U": {**uz, "shine": round(u, 4), "basis": "ảnh"}}


def questions_needed(zones: dict) -> list[str]:
    """Luôn hỏi đủ ba câu: ngưỡng độ bóng dầu chưa được hiệu chỉnh trên đủ ảnh thật nên ảnh KHÔNG được tự quyết vùng T;
    độ khô và độ nhạy cảm thì ảnh không nhìn ra. `zones` vẫn được giữ để sau này bỏ câu dầu khi đã hiệu chỉnh."""
    return ["oil", "tight", "sensitive"]


# Nhóm tổn thương của QĐ 75/QĐ-BYT theo tên lớp của mô hình (nhãn AcneSCU). Sẹo không tính vào mức độ trứng cá.
NON_INFLAMMATORY = ("closed_comedo", "open_comedo")       # nhân mụn: đầu trắng (đóng), đầu đen (mở)
INFLAMMATORY = ("papule", "pustule")                      # tổn thương viêm: sẩn viêm, mụn mủ
NODULAR = ("nodule",)                                     # nang / cục
SCARS = ("atrophic_scar", "hypertrophic_scar")            # sẹo lõm, sẹo lồi
# Nang / cục chỉ đủ để khuyên gặp bác sĩ khi mô hình chắc từ 0,30: ngưỡng cao nhất vẫn giữ số ảnh val có nang được phát hiện,
# và ít báo nhầm trên mặt bình thường (`ml/skin/README.md`).
NODULE_SURE = 0.30
# Lời khuyên về sẹo chỉ bật khi một ảnh có từ SCAR_ADVICE_FROM khung sẹo điểm từ SCAR_SURE: trên ảnh có nhãn bác sĩ, quy tắc này
# bật ở 82 % ảnh có từ 10 sẹo và 22 % ảnh có 3–9 sẹo; trên mặt bình thường dưới 5 % (`ml/skin/README.md`).
SCAR_SURE, SCAR_ADVICE_FROM = 0.30, 5
# Khung sẹo chỉ được khoanh và đếm khi điểm từ SCAR_MIN VÀ cạnh dài không quá SCAR_MAX_SIZE cạnh dài ảnh: khung sẹo điểm thấp
# hoặc to hơn sẹo thật (99 % sẹo có nhãn bác sĩ nhỏ hơn 5,1 % cạnh ảnh) phần lớn là rãnh cánh mũi, bóng đổ trên ảnh cận.
# Mụn giữ ngưỡng chung của mô hình nên mức độ trứng cá không đổi (`ml/skin/README.md`).
SCAR_MIN, SCAR_MAX_SIZE = 0.20, 0.05
# Nang / cục cùng kiểu: môi trên ảnh cận (không có điểm mốc để loại) từng bị khoanh thành nang điểm thấp, cạnh ~ 21 % ảnh.
# Nang thật lớn nhất có nhãn bác sĩ ~ 6 % cạnh ảnh cả mặt (ảnh cận phóng ~ 2 lần) -> giới hạn 15 % (`ml/skin/README.md`).
NODULE_MIN, NODULE_MAX_SIZE = 0.20, 0.15
LEGACY_LEVELS = {"ít": "nhẹ", "nhiều": "nặng", "rất nhiều": "nặng"}     # lần phân tích làm trước khi đổi thang


def lesion_counts(measures: dict | None) -> dict[str, int]:
    """Số tổn thương mỗi loại: lấy ảnh thấy nhiều nhất cho từng loại (các góc chụp chồng lên nhau nên không cộng dồn)."""
    out: dict[str, int] = {}
    for kinds in ((measures or {}).get("lesions") or {}).values():
        for kind, n in kinds.items():
            out[kind] = max(out.get(kind, 0), n)
    return out


def typed(counts: dict[str, int]) -> bool:
    """Mô hình có tách loại tổn thương không (mô hình cũ chỉ có một lớp "acne")."""
    return any(k in counts for k in (*NON_INFLAMMATORY, *INFLAMMATORY, *NODULAR, *SCARS))


def byt_groups(counts: dict[str, int]) -> dict[str, int]:
    return {"non_inflammatory": sum(counts.get(k, 0) for k in NON_INFLAMMATORY),
            "inflammatory": sum(counts.get(k, 0) for k in INFLAMMATORY),
            "nodular": sum(counts.get(k, 0) for k in NODULAR),
            "scars": sum(counts.get(k, 0) for k in SCARS)}


def byt_level(counts: dict[str, int]) -> str:
    """Mức độ trứng cá theo QĐ 75/QĐ-BYT 2015 trên số tổn thương từng loại. Văn bản ghi mức nhẹ "tổng dưới 30" nhưng mức vừa
    "20–125 tổng tổn thương"; áp theo cách đọc nhất quán: vừa khi tổng từ 30. Số đếm từ ảnh là ước tính (mô hình có thể bỏ sót).
    nặng: > 5 nang / cục, hoặc > 100 nhân mụn, hoặc > 50 tổn thương viêm, hoặc tổng > 125;
    vừa: >= 20 nhân mụn, hoặc >= 15 tổn thương viêm, hoặc tổng >= 30; còn lại: nhẹ."""
    g = byt_groups(counts)
    total = g["non_inflammatory"] + g["inflammatory"] + g["nodular"]
    if total < ACNE_FROM:
        return LEVELS[0]
    if g["nodular"] > 5 or g["non_inflammatory"] > 100 or g["inflammatory"] > 50 or total > 125:
        return "nặng"
    if g["non_inflammatory"] >= 20 or g["inflammatory"] >= 15 or total >= 30:
        return "vừa"
    return "nhẹ"


def result_level(result: dict) -> str:
    """Mức mụn đã lưu của một lần phân tích, đổi các từ của thang cũ sang thang hiện hành (ít -> nhẹ, nhiều -> nặng)."""
    level = result.get("acne_level") or acne_level(result.get("acne_total", 0))
    return LEGACY_LEVELS.get(level, level)


def acne_level(n: int) -> str:
    """Mức độ mụn theo thang Bộ Y tế từ số nốt model đếm được trên một ảnh."""
    if n < ACNE_FROM:
        return LEVELS[0]
    return LEVELS[1 + sum(n >= cut for cut in ACNE_CUTS)]


def region_level(n: int) -> str:
    """Mức độ mụn của một vùng mặt (trán, má, cằm...)."""
    return ("không thấy rõ", "ít", "vừa", "nhiều")[sum(n >= cut for cut in REGION_CUTS)]




def _face_total(acne_by_region: dict[str, int], measures: dict | None) -> int:
    """Số nốt trên ảnh có khuôn mặt: nhiều góc thì lấy khung hình nhiều nốt nhất (ngưỡng mức độ khớp trên MỘT ảnh)."""
    frame_totals = ((measures or {}).get("acne_frames") or {}).get("totals")
    return max(frame_totals.values()) if frame_totals else sum(acne_by_region.values())


def _closeup_max(measures: dict | None) -> int:
    return max((c["count"] for c in (measures or {}).get("closeups", [])), default=0)


def acne_total(acne_by_region: dict[str, int], measures: dict | None = None) -> int:
    """Số nốt nhiều nhất thấy trên một ảnh (ảnh có khuôn mặt hoặc ảnh cận) — dùng cho xu hướng qua các lần."""
    return max(_face_total(acne_by_region, measures), _closeup_max(measures))


def overall_acne_level(acne_by_region: dict[str, int], measures: dict | None = None) -> str:
    """Mức mụn chung. Mô hình tách loại tổn thương -> đúng bảng QĐ 75 (`byt_level`); mô hình một lớp -> theo số nốt."""
    counts = lesion_counts(measures)
    return byt_level(counts) if typed(counts) else acne_level(acne_total(acne_by_region, measures))


def acne_overview(acne_by_region: dict[str, int], measures: dict | None = None) -> dict:
    """Mức độ mụn chung và theo vùng — một nguồn duy nhất cho màn hình câu hỏi, báo cáo và lời giải thích."""
    level = overall_acne_level(acne_by_region, measures)
    regions = {r: region_level(n) for r, n in acne_by_region.items() if n >= REGION_CUTS[0]}
    closeups = [c["count"] for c in (measures or {}).get("closeups", [])]
    return {"level": level, "regions": regions if level != LEVELS[0] else {}, "closeups": closeups}


def _answer_zone(zone: dict, answer: str | None, mapping: dict[str, str]) -> dict:
    if answer not in mapping:
        label = zone["label"] if zone["label"] != "chưa rõ" else "thường"
        return {**zone, "label": label}
    label = mapping[answer]
    basis = "ảnh + câu trả lời" if zone["label"] == label else "câu trả lời"
    return {**zone, "label": label, "confidence": "cao" if basis == "ảnh + câu trả lời" else "trung bình", "basis": basis}


def capture_info(quality: dict | None, photos: list[str], measures: dict | None = None) -> dict:
    """Ảnh đầu vào tốt tới đâu: các ảnh đã dùng (front / left / right / close-N), độ chi tiết của ảnh thẳng, và ghi chú nói
    thật với khách về giới hạn của ảnh (không yêu cầu khách chụp lại: ảnh nào có da cũng được phân tích)."""
    has_front = "front" in photos
    sharpness = float((quality or {}).get("sharpness") or 0.0)
    detail = "low" if quality and has_front and sharpness < DETAIL_OK else "ok"
    notes = []
    issues = (measures or {}).get("photo_issues") or {}
    if issues:
        parts = [(f"Ảnh {photos.index(name) + 1} " if len(photos) > 1 else "Ảnh ")
                 + ", ".join(ISSUE_LABELS.get(code, code) for code in codes)
                 for name, codes in issues.items() if name in photos]
        notes.append("; ".join(parts) + " nên mô hình có thể bỏ sót một số dấu hiệu.")
    elif detail == "low":
        notes.append("Ảnh hơi ít chi tiết nên mô hình có thể bỏ sót nốt mụn nhỏ.")
    if not has_front:
        notes.append("Chưa có ảnh nhìn thẳng nên vùng da đỏ, nếp nhăn và độ bóng dầu chưa đo từ ảnh; loại da dựa trên câu trả lời "
                     "của bạn.")
    if not {"front", "left", "right"} <= set(photos):
        notes.append("Có đủ 3 ảnh (nhìn thẳng, nghiêng trái, nghiêng phải) thì kết quả sẽ đầy đủ và chính xác hơn.")
    return {"views": len(photos), "photos": photos, "detail": detail, "sharpness": round(sharpness, 1), "notes": notes}


def finalize(zones: dict, answers: dict[str, str], acne_by_region: dict[str, int], measures: dict | None = None,
             quality: dict | None = None, photos: list[str] | None = None) -> dict:
    """Kết luận cuối cùng sau khi khách trả lời (hoặc bỏ qua) các câu hỏi. `measures`: số đo bổ sung từ ảnh (độ đỏ...);
    `quality` / `photos`: chất lượng ảnh chính và các ảnh đã dùng (xem `capture_info`)."""
    t = _answer_zone(zones["T"], answers.get("oil"), {"oily": "dầu", "slight": "dầu" if zones["T"]["label"] == "dầu" else "thường",
                                                      "none": "thường"})
    u = _answer_zone(zones["U"], answers.get("tight"), {"dry": "khô", "normal": "thường", "oily": "dầu"})

    if t["label"] == "dầu":
        base, display = OILY, ("Da dầu" if u["label"] == "dầu" else "Da hỗn hợp thiên dầu")
    elif u["label"] == "khô":
        base, display = DRY, "Da khô"
    else:
        base, display = NORMAL, "Da thường"
    skin_types = [base]

    total = acne_total(acne_by_region, measures)
    level = overall_acne_level(acne_by_region, measures)
    counts = lesion_counts(measures)
    groups = byt_groups(counts) if typed(counts) else None
    if LEVELS.index(level) >= LEVELS.index("vừa"):
        skin_types.append(ACNE)
    sensitive = answers.get("sensitive")
    if sensitive == "often":
        skin_types.append(SENSITIVE)
        display += ", nhạy cảm"

    concerns = []
    if level != LEVELS[0]:
        acne = {"id": "acne", "label": "Mụn trứng cá", "level": level, "regions": acne_overview(acne_by_region, measures)["regions"],
                "basis": "ảnh (mô hình tìm được khoảng hai phần ba số nốt)"}
        if _closeup_max(measures):
            acne["where"] = ["ảnh chụp cận"]
        if groups:
            acne["lesions"] = {k: groups[k] for k in ("non_inflammatory", "inflammatory", "nodular")}
            acne["basis"] = "ảnh, thang QĐ 75/QĐ-BYT (mức ước tính: mô hình có thể bỏ sót hoặc nhận nhầm tổn thương)"
        concerns.append(acne)
    if groups and groups["scars"]:
        concerns.append({"id": "scar", "label": "Sẹo mụn", "level": f"{groups['scars']} vết",
                         "lesions": {k: counts.get(k, 0) for k in SCARS}, "basis": "ảnh"})
    if t["label"] == "dầu":
        concerns.append({"id": "oil", "label": "Dầu thừa vùng chữ T", "level": "vừa" if u["label"] != "dầu" else "nhiều",
                         "basis": t["basis"]})
    if u["label"] == "khô":
        concerns.append({"id": "dry", "label": "Vùng má khô, căng", "level": "vừa", "basis": u["basis"]})
    if sensitive == "often":
        concerns.append({"id": "sensitive", "label": "Da nhạy cảm, dễ kích ứng", "level": "vừa", "basis": "câu trả lời"})
    elif sensitive == "sometimes":
        concerns.append({"id": "reactive", "label": "Thỉnh thoảng kích ứng", "level": "ít", "basis": "câu trả lời"})
    # Nếp nhăn chỉ nêu thành vấn đề khi từ hai vùng trở lên ở mức "nhiều" (luật "một vùng" báo nhầm nhiều hơn hẳn); cả ba vùng
    # "nhiều" thì mức chung là "nhiều".
    zone_levels = wrinkle_levels(((measures or {}).get("wrinkles") or {}).get("density") or {})
    lines = [z for z, lv in zone_levels.items() if lv == "nhiều"]
    if len(lines) >= 2:
        concerns.append({"id": "wrinkle", "label": "Nếp nhăn", "level": "nhiều" if len(lines) >= 3 else "vừa",
                         "where": [ZONE_LABELS[z].lower() for z in lines],
                         "basis": "ảnh (mô hình tô nếp nhăn, so với 800 khuôn mặt mẫu; nếp do cười hay nhíu mày cũng được tính)"})
    red = redness_levels((measures or {}).get("redness") or {})
    red_parts = {name: lv for name, lv in red.items() if lv != "không thấy rõ"}
    if red_parts:
        concerns.append({"id": "redness", "label": "Đỏ da", "level": "nhiều" if "nhiều" in red_parts.values() else "vừa",
                         "where": [{"cheeks": "hai má", "nose": "mũi"}[n] for n in red_parts],
                         "basis": "đo màu trên ảnh (đỏ hơn khoảng 9 trong 10 khuôn mặt mẫu; phụ thuộc ánh sáng)"})

    # Bộ Y tế: từ mức vừa đã cần thuốc uống do bác sĩ kê; nang / cục thì luôn cần bác sĩ khám.
    scar_care = (measures or {}).get("sure_scars", 0) >= SCAR_ADVICE_FROM
    sure_nodules = (measures or {}).get("sure_nodules", groups["nodular"] if groups else 0)
    see_doctor = LEVELS.index(level) >= LEVELS.index("vừa") or sure_nodules > 0
    result = {"skin_types": skin_types, "display_type": display, "zones": {"T": t, "U": u}, "concerns": concerns,
              "acne_total": total, "acne_level": level, "see_doctor": see_doctor, "scar_care": scar_care,
              **({"lesions": groups} if groups else {}),
              "capture": capture_info(quality, photos or ["front"], measures)}
    result["summary"] = summary_text(result, acne_by_region)
    return result


def summary_text(result: dict, acne_by_region: dict[str, int]) -> str:
    """Đoạn giải thích tất định (không gọi LLM) — đọc thành tiếng được, không bịa thêm gì ngoài số đo."""
    t, u = result["zones"]["T"], result["zones"]["U"]
    parts = [f"Kết quả tham khảo: da bạn thuộc nhóm {result['display_type'].lower()}."]
    parts.append(f"Vùng chữ T (trán, mũi, cằm) {t['label']} — dựa trên {t['basis']}; "
                 f"vùng má {u['label']} — dựa trên {u['basis']}.")
    if result["acne_level"] != LEVELS[0]:
        where = [REGION_LABELS[r].lower() for r, n in sorted(acne_by_region.items(), key=lambda x: -x[1]) if n][:2]
        place = f", tập trung ở {' và '.join(where)}" if where else " trên ảnh chụp cận"
        g = result.get("lesions")
        if g:
            parts.append(f"Mụn trứng cá ở mức {result['acne_level']} theo thang của Bộ Y tế (QĐ 75/QĐ-BYT){place}: "
                         f"{g['non_inflammatory']} nhân mụn (đầu đen, đầu trắng), {g['inflammatory']} tổn thương viêm (sẩn, "
                         f"mụn mủ), {g['nodular']} nang / cục. Mô hình có thể bỏ sót hoặc nhận nhầm tổn thương nên đây là mức ước tính.")
        else:
            parts.append(f"Mô hình nhận thấy dấu hiệu mụn{place}. Mô hình chưa tách được loại mụn nên mức độ chỉ để tham khảo.")
        if result.get("capture", {}).get("detail") == "low":
            parts.append("Ảnh hơi ít chi tiết nên số nốt thật có thể nhiều hơn.")
    elif result.get("capture", {}).get("detail") == "low":
        parts.append("Mô hình chưa thấy dấu hiệu mụn rõ, nhưng ảnh hơi ít chi tiết nên chưa thể khẳng định là không có mụn. "
                     "Bạn chụp lại gần hơn, đủ sáng, bỏ kính để kiểm tra kỹ hơn.")
    else:
        parts.append("Mô hình không thấy dấu hiệu mụn rõ trên ảnh.")
    wrinkle_concern = next((c for c in result["concerns"] if c["id"] == "wrinkle"), None)
    if wrinkle_concern:
        parts.append(f"Mô hình thấy nhiều nếp nhăn ở vùng {', '.join(wrinkle_concern['where'])} so với mặt bằng chung "
                     "(nếp do cười hay nhíu mày cũng được tính).")
    red_concern = next((c for c in result["concerns"] if c["id"] == "redness"), None)
    if red_concern:
        parts.append(f"Vùng {' và '.join(red_concern['where'])} đỏ hơn phần lớn khuôn mặt mẫu; nên ưu tiên thành phần làm dịu. "
                     "Phép đo màu phụ thuộc ánh sáng nên chỉ để tham khảo.")
    if any(c["id"] == "sensitive" for c in result["concerns"]):
        parts.append("Vì da bạn dễ kích ứng, nên ưu tiên thành phần làm dịu và tránh hoạt chất mạnh.")
    if result.get("scar_care"):
        parts.append("Ảnh có nhiều vết giống sẹo mụn. Mỹ phẩm chỉ hỗ trợ làm mờ thâm và sẹo nông; sẹo lõm hay sẹo lồi cần bác sĩ da "
                     "liễu khám để chọn cách điều trị, và nên điều trị mụn ổn định trước.")
    if result["see_doctor"]:
        why = (f"Mụn ở mức {result['acne_level']} thường cần bác sĩ điều trị"
               if LEVELS.index(result["acne_level"]) >= LEVELS.index("vừa") else "Ảnh có tổn thương giống nang / cục, loại mụn cần bác sĩ khám")
        # Lời khuyên y tế giữ nguyên (gặp bác sĩ da liễu); dịch vụ của cửa hàng là chuyên viên tư vấn, không phải bác sĩ.
        from chatbot.core.shop_settings import shop_name
        parts.append(f"{why} — bạn nên đi khám bác sĩ da liễu; nếu muốn, bạn có thể đặt lịch soi da & tư vấn 1:1 với chuyên viên "
                     f"tư vấn tại {shop_name()} để được xem da trực tiếp.")
    return " ".join(parts)
