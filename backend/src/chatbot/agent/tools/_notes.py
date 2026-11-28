"""Thông tin thêm cho sản phẩm trong kết quả các tool gợi ý: điểm nổi bật sát nhu cầu của khách và lưu ý khi dùng.

Cả hai đều lấy từ dữ liệu của cửa hàng: `highlights` và hướng dẫn dùng của chính sản phẩm, hoạt chất trong bảng thành phần.
Lưu ý chỉ áp cho sản phẩm chăm sóc da mặt có hoạt chất mạnh; câu của nhà bán được ưu tiên hơn khuyến cáo chung.
"""
from __future__ import annotations

import re
import unicodedata

from chatbot.skin.routine import AVOID_FOR_SENSITIVE, STRONG_ACTIVES

FACE_GROUP = "Chăm Sóc Da Mặt"          # dầu gội, sữa tắm, dung dịch vệ sinh có BHA / AHA: không nêu lưu ý về da mặt
RINSE_OFF = {"Sữa rửa mặt", "Tẩy trang"}    # rửa trôi ngay: acid không lưu trên da (routine cũng cho phép acid ở hai bước này)
SENSITIVE_SKIN = "Da nhạy cảm"
MAX_HIGHLIGHTS = 2
HIGHLIGHT_WIDTH = 160

EXTRAS = """
MATCH (p:Product) WHERE p.id IN $names
RETURN p.id AS product, coalesce(p.highlights, []) AS highlights, p.usage_instructions AS usage,
       [(p)-[:CONTAINS_INGREDIENT]->(i) | i.id] AS ingredients,
       [(p)-[:SUITABLE_FOR]->(s) | s.id]        AS skin_types,
       [(p)-[:IN_GROUP]->(g) | g.id][0]         AS category_group,
       [(p)-[:HAS_CATEGORY]->(c) | c.id][0]     AS category
"""

# Câu trong hướng dẫn dùng của nhà bán được coi là lưu ý: mẫu chặt, vì phần này lẫn nhiều câu quảng cáo
_SELLER_CAUTIONS = [
    re.compile(r"\b\d\s*[-–]\s*\d\s*lần\s*/?\s*(?:mỗi\s*|một\s*|1\s*)?tuần|\b(?:một|1)\s*lần\s*/?\s*(?:mỗi\s*|một\s*|1\s*)?tuần"
               r"|cách (?:ngày|nhật)", re.IGNORECASE),                                                   # tần suất
    re.compile(r"(?:dùng|thoa|sử dụng|kết hợp)[^.;\n]{0,40}chống nắng", re.IGNORECASE),
    re.compile(r"không (?:sử dụng|dùng|thoa)[^.;\n]{0,60}(?:da nhạy cảm|tổn thương|trầy xước|vết thương|mang thai|có thai|cho con bú)",
               re.IGNORECASE),
    re.compile(r"(?:ngưng|ngừng|dừng) (?:sử dụng|dùng)[^.;\n]{0,60}(?:kích ứng|mẩn|ngứa|bất thường)", re.IGNORECASE),
]
_SENTENCE = re.compile(r"(?<=[.!?;\n])\s+|\s+-\s+(?=[A-ZÀ-Ỹ])|\s+(?=Lưu ý\s*:)|\s+(?=Bước \d)")
_LEAD = re.compile(r"^(?:[-–•*⇒\s]+|Lưu ý\s*:\s*|Bước \d+\s*:\s*|Mẹo nhỏ\s*:\s*|Tip[^:]{0,25}:\s*)+", re.IGNORECASE)
# có dấu lẫn không dấu; "dễ đỏ" chỉ nhận khi có dấu ("de do" còn là "dễ đổ dầu")
_SENSITIVE = re.compile(r"nhạy cảm|kích ứng|dễ (?:bị )?(?:đỏ|mẩn)|mẩn đỏ|dị ứng|nhay cam|kich ung|man do|di ung")
_NO_BRACKETS = str.maketrans("[]{}", "()()")
ACTIVE_LABELS = {"Salicylic Acid (BHA)": "BHA", "AHA": "AHA", "PHA": "PHA", "Retinol": "Retinol"}
# Khuyến cáo chung theo hoạt chất — chỉ những ý có nguồn da liễu (danh sách nguồn: docs/bao-cao-du-an.md, phần lưu ý khi dùng):
#   acid mới dùng thì dùng thưa rồi tăng dần, kích ứng thì giảm hoặc ngưng (MedlinePlus; AAD); AHA làm da nhạy nắng hơn (FDA;
#   Bệnh viện Da liễu Trung ương); BHA: FDA khuyên chống nắng như một biện pháp phòng ngừa;
#   retinoid: bắt đầu cách ngày, dùng buổi tối, chống nắng ban ngày, không dùng khi mang thai (AAD; Bệnh viện Da Liễu TP.HCM;
#   NICE NG198); da nhạy cảm không nên chọn sản phẩm có retinoid hoặc AHA (Bệnh viện Da Liễu TP.HCM).
# Không có con số "mấy lần một tuần" vì không nguồn nào nêu; tần suất cụ thể chỉ lấy từ hướng dẫn của nhà bán.
ACIDS = ("Salicylic Acid (BHA)", "AHA")
ACID_NOTE = ("Sản phẩm có {acids}: mới dùng thì dùng thưa rồi tăng dần khi da đã quen; da đỏ rát hoặc châm chích kéo dài thì giảm số "
             "lần hoặc ngưng; {sun}.")
SUN_WITH_AHA = "ban ngày cần dùng kem chống nắng vì AHA làm da nhạy cảm hơn với ánh nắng"
SUN_WITH_BHA = "ban ngày nên dùng kem chống nắng"
RETINOL_NOTE = ("Sản phẩm có Retinol: chỉ dùng buổi tối, mới dùng thì cách ngày rồi tăng dần; ban ngày cần dùng kem chống nắng; "
                "không dùng khi mang thai.")
SENSITIVE_NOTE = "Da nhạy cảm: thử sản phẩm trước ở một vùng da nhỏ rồi mới dùng cho cả mặt."
SENSITIVE_AVOID = " {names} có {actives}, nhóm dễ làm da nhạy cảm kích ứng thêm: nên ưu tiên sản phẩm khác."


def _plain(text: str) -> str:
    text = unicodedata.normalize("NFD", (text or "").lower().replace("đ", "d"))
    return "".join(c for c in text if unicodedata.category(c) != "Mn")


def _words(text: str) -> set[str]:
    return {w for w in re.findall(r"\w+", _plain(text)) if len(w) > 2}


def _shorten(text: str, width: int) -> str:
    if len(text) <= width:
        return text
    cut = text[:width]
    return cut[:cut.rfind(" ")].rstrip(",;:") + "…"


def is_sensitive(*texts: str) -> bool:
    """Khách nêu da nhạy cảm / dễ kích ứng (trong câu hỏi hoặc tham số loại da)."""
    return bool(_SENSITIVE.search(" ".join(t for t in texts if t).lower()))


def pick_highlights(items: list[str], name: str, wanted: str) -> list[str]:
    """Tối đa MAX_HIGHLIGHTS điểm nổi bật chung nhiều chữ nhất với nhu cầu của khách; bằng nhau thì giữ thứ tự của nguồn.
    Điểm mở đầu bằng chính tên sản phẩm thì bỏ phần tên."""
    cleaned = []
    for item in items:
        item = item.strip()
        if item.lower().startswith(name.lower()):
            item = item[len(name):].lstrip(" ,:-–")
        if len(item) >= 15:
            cleaned.append(item)
    need = _words(wanted)
    ranked = sorted(enumerate(cleaned), key=lambda pair: (-len(_words(pair[1]) & need), pair[0]))
    return [_shorten(item, HIGHLIGHT_WIDTH) for _, item in sorted(ranked[:MAX_HIGHLIGHTS])]


def seller_cautions(usage: str | None) -> list[str]:
    """Các câu lưu ý trong hướng dẫn dùng của nhà bán: mỗi mẫu lấy câu đầu tiên khớp, nguyên văn (bỏ nhãn "Lưu ý:", "Bước 2:")."""
    sentences = [_LEAD.sub("", s).strip() for s in _SENTENCE.split(usage or "")]
    found = []
    for pattern in _SELLER_CAUTIONS:
        hit = next((s for s in sentences if 15 <= len(s) <= 220 and pattern.search(s)), None)
        if hit and hit not in found:
            found.append(hit)
    return found


def fetch_extras(graph, names: list[str]) -> dict[str, dict]:
    return {r["product"]: r for r in graph.query(EXTRAS, params={"names": names})} if names else {}


def caution_note(extras: dict[str, dict], names: list[str], sensitive: bool) -> str:
    """Dòng `LƯU Ý KHI DÙNG` cho các sản phẩm da mặt lưu trên da có hoạt chất mạnh trong thành phần chính (đồ thị chỉ nối sản phẩm
    với thành phần chính nhà bán nêu), theo thứ tự `names`; rỗng khi không sản phẩm nào cần."""
    lines, used, risky = [], set(), {}
    for name in names:
        extra = extras.get(name)
        if not extra or extra["category_group"] != FACE_GROUP or extra["category"] in RINSE_OFF:
            continue
        actives = [a for a in STRONG_ACTIVES if a in extra["ingredients"]]
        seller = seller_cautions(extra["usage"]) if actives else []
        if not actives or (actives == ["PHA"] and not seller and not sensitive):      # chỉ có PHA: không có khuyến cáo chung nào để nêu
            continue
        used.update(actives)
        line = f"- {name}: có {', '.join(ACTIVE_LABELS[a] for a in actives)}"
        lines.append(line + ("; nhà bán hướng dẫn: " + " ".join(s.rstrip(".") + "." for s in seller) if seller else ""))
        if sensitive and SENSITIVE_SKIN not in extra["skin_types"] and (avoid := [a for a in actives if a in AVOID_FOR_SENSITIVE]):
            risky[name] = avoid                       # sản phẩm chính cửa hàng ghi hợp da nhạy cảm thì không cảnh báo
    if not lines:
        return ""
    if acids := [a for a in ACIDS if a in used]:
        lines.append("- " + ACID_NOTE.format(acids=" / ".join(ACTIVE_LABELS[a] for a in acids), sun=SUN_WITH_AHA if "AHA" in used else SUN_WITH_BHA))
    if "Retinol" in used:
        lines.append("- " + RETINOL_NOTE)
    if sensitive:
        avoid = sorted({ACTIVE_LABELS[a] for found in risky.values() for a in found})
        lines.append("- " + SENSITIVE_NOTE + (SENSITIVE_AVOID.format(names=", ".join(risky), actives=" / ".join(avoid)) if risky else ""))
    # các lớp đọc kết quả tool tìm JSON từ dấu "[" / "{" đầu tiên: dòng ghi chú đứng trước không được chứa các dấu đó ("[Mini] ...")
    note = "\n".join(lines).translate(_NO_BRACKETS)
    return f"(LƯU Ý KHI DÙNG — nêu ở mục **Lưu ý** cuối câu trả lời cho sản phẩm bạn có giới thiệu, giữ đúng ý, không thêm ý khác:\n{note})"


def add_details(graph, rows: list[dict], wanted: str, sensitive: bool) -> str:
    """Gắn `highlights` sát nhu cầu của khách vào từng hàng sản phẩm (sửa tại chỗ); trả dòng `LƯU Ý KHI DÙNG` (hoặc rỗng)."""
    names = [r["product"] for r in rows if r.get("product")]
    extras = fetch_extras(graph, names)
    for row in rows:
        extra = extras.get(row.get("product"))
        if extra and (picked := pick_highlights(extra["highlights"], row["product"], wanted)):
            row["highlights"] = picked
    return caution_note(extras, names, sensitive)
