"""Nhận xét tiến triển ở Hành trình da: so lần phân tích gần nhất với một lần trước đó SO SÁNH ĐƯỢC.

Hai lần chỉ so sánh được khi cùng phiên bản mô hình và cùng bộ ảnh (có / không ảnh thẳng, ảnh nghiêng, ảnh cận: mỗi kiểu ảnh
đếm nốt theo cách riêng; mô hình mụn cũ chỉ tìm khoảng 9 % số nốt) — nếu không, "da đỡ mụn" có thể chỉ là do đổi cách đo.
Chỉ nói về DẤU HIỆU MỤN và LOẠI DA: độ đỏ và nếp nhăn đổi theo ánh sáng, biểu cảm nên không dùng để kết luận xu hướng.
Gemini (nếu bật) chỉ diễn đạt lại `facts`; lỗi / quá hạn thì dùng câu mẫu tất định.
"""
from __future__ import annotations

import hashlib
import json

from chatbot.skin.classify import LEVELS as ACNE_ORDER
from chatbot.skin.classify import result_level

PROMPT = """Bạn là chuyên viên tư vấn chăm sóc da của cửa hàng mỹ phẩm. Viết nhận xét tiến triển làn da cho khách.

DỮ LIỆU (hệ thống đã đo; bạn KHÔNG nhìn thấy ảnh):
{facts}

Yêu cầu:
- 2 đến 4 câu ngắn, tối đa 70 từ, tiếng Việt, xưng "mình", gọi khách là "bạn". Không markdown, không emoji, không gạch đầu dòng.
- Chỉ so sánh "lan_gan_nhat" với "lan_so_sanh" về dấu hiệu mụn và loại da, dùng đúng từ mức độ trong dữ liệu, nêu ngày của hai lần.
- Không nêu nguyên nhân, không chẩn đoán, không nhắc tới sản phẩm, không nói về độ đỏ hay nếp nhăn.
- Câu cuối khuyên giữ routine đều và phân tích lại cùng cách sau khoảng một tuần; nhắc kết quả chỉ để tham khảo."""


def _kind(row: dict) -> frozenset[str]:
    """Bộ ảnh của một lần: {"front", "sides", "close"} tuỳ có ảnh thẳng / ảnh nghiêng / ảnh cận."""
    photos = row.get("photos") or ["front"]
    return frozenset({"front": "front", "left": "sides", "right": "sides"}.get(p, "close") for p in photos)


def _local(moment):
    """Giờ cửa hàng (cơ sở dữ liệu lưu UTC; không đổi thì lần phân tích lúc 3 giờ sáng bị ghi sang ngày hôm trước)."""
    from chatbot.core.config import get_settings

    return moment.astimezone(get_settings().booking.tz) if moment.tzinfo else moment


def _point(row: dict, with_time: bool = False) -> dict:
    result = row["result"] or {}
    return {"ngay": _local(row["created_at"]).strftime("%H:%M %d/%m/%Y" if with_time else "%d/%m/%Y"),
            "loai_da": result.get("display_type"),
            "muc_mun": result_level(result)}


def facts(rows: list[dict]) -> dict | None:
    """`rows`: các lần ĐÃ HOÀN TẤT, cũ -> mới, mỗi dòng có created_at, photos, model_version, result. Dưới hai lần -> None."""
    if len(rows) < 2:
        return None
    latest = rows[-1]
    same = [r for r in rows[:-1] if r["model_version"] == latest["model_version"] and _kind(r) == _kind(latest)]
    same_day = bool(same) and _local(same[0]["created_at"]).date() == _local(latest["created_at"]).date()   # cùng ngày: ghi cả giờ
    out = {"so_lan": len(rows), "lan_gan_nhat": _point(latest, same_day), "lan_so_sanh": _point(same[0], same_day) if same else None}
    if same:
        a, b = ACNE_ORDER.index(out["lan_so_sanh"]["muc_mun"]), ACNE_ORDER.index(out["lan_gan_nhat"]["muc_mun"])
        out["xu_huong_mun"] = "giảm" if b < a else "tăng" if b > a else "giữ nguyên"
    return out


def cache_key(owner: str, f: dict) -> str:
    """Khoá lưu đệm theo NỘI DUNG so sánh: thêm, xoá hay nhận một lần phân tích đều làm đổi khoá."""
    return "skin:progress:" + hashlib.sha1(json.dumps([owner, f], ensure_ascii=False, sort_keys=True).encode()).hexdigest()


def template(f: dict) -> str:
    latest, base = f["lan_gan_nhat"], f["lan_so_sanh"]
    if base is None:
        return (f"Lần phân tích ngày {latest['ngay']} dùng cách đo khác các lần trước (đổi mô hình hoặc đổi cách lấy hình) nên chưa "
                "so sánh được. Bạn phân tích lại cùng cách sau khoảng một tuần để thấy da thay đổi thế nào nhé.")
    trend = {"giảm": f"giảm từ mức {base['muc_mun']} xuống mức {latest['muc_mun']}",
             "tăng": f"tăng từ mức {base['muc_mun']} lên mức {latest['muc_mun']}",
             "giữ nguyên": f"vẫn ở mức {latest['muc_mun']}"}[f["xu_huong_mun"]]
    skin = (f"Loại da vẫn là {latest['loai_da'].lower()}." if latest["loai_da"] == base["loai_da"] or not base["loai_da"]
            else f"Loại da ghi nhận đổi từ {base['loai_da'].lower()} sang {latest['loai_da'].lower()} (theo câu trả lời của bạn).")
    return (f"So với ngày {base['ngay']}, dấu hiệu mụn ngày {latest['ngay']} {trend}. {skin} "
            "Bạn giữ routine đều và phân tích lại cùng cách sau khoảng một tuần nhé; kết quả chỉ để tham khảo.")


def narrate(f: dict, use_gemini: bool, writers: list | None = None, deadline: float | None = None) -> tuple[str, str]:
    """(đoạn nhận xét, nguồn `gemini` | `template`). Không có mốc so sánh được thì luôn dùng câu mẫu (không có gì để diễn đạt)."""
    if use_gemini and f["lan_so_sanh"] is not None:
        from chatbot.skin.explain import DEADLINE, write_text

        text = write_text(PROMPT.format(facts=json.dumps(f, ensure_ascii=False, indent=1)), writers, deadline or DEADLINE)
        if text:
            return text, "gemini"
    return template(f), "template"
