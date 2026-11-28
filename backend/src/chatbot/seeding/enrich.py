"""Hàm thuần bổ sung dữ liệu sản phẩm từ chính văn bản nguồn (tên, mô tả, bảng thành phần) — không đoán bừa.

Quy tắc chung: chỉ thêm giá trị khi văn bản nguồn nói rõ (cụm từ / tên INCI khớp ranh giới từ); câu phủ định bị bỏ qua.
Riêng `synth_reviews` là chỉ số GIẢ LẬP (nguồn Lâm Thảo không có đánh giá) — tất định theo `random.Random` truyền vào.
"""
from __future__ import annotations

import math
import re
import unicodedata
from random import Random

SKIN_TYPES = ("Da dầu/Hỗn hợp dầu", "Da khô/Hỗn hợp khô", "Da nhạy cảm", "Da mụn", "Da thường/Mọi loại da")


def _norm(text) -> str:
    if text is None or (isinstance(text, float) and math.isnan(text)):
        return ""
    return unicodedata.normalize("NFC", str(text))


def _dedup(items):
    seen, out = set(), []
    for item in items:
        key = item.lower()
        if item and key not in seen:
            seen.add(key)
            out.append(item)
    return out


# Loại da
def split_skin_types(value) -> list[str]:
    """'Da thường/Mọi loại da, Da nhạy cảm' -> danh sách giá trị chuẩn, bỏ trùng và bỏ 'Đang cập nhật'."""
    parts = [p.strip() for p in _norm(value).split(",")]
    return _dedup([p for p in parts if p in SKIN_TYPES])


_SKIN_RULES = [
    ("Da dầu/Hỗn hợp dầu", r"\bda (?:dầu|nhờn)\b|\bhỗn hợp (?:thiên )?dầu\b"),
    ("Da khô/Hỗn hợp khô", r"\bda khô\b|\bhỗn hợp (?:thiên )?khô\b"),
    ("Da nhạy cảm", r"\bnhạy cảm\b"),
    ("Da mụn", r"\bda (?:dầu )?mụn\b|\bda (?:đang )?(?:bị|có) mụn\b"),
    ("Da thường/Mọi loại da", r"\bmọi loại da\b|\bda thường\b"),
]
_NEGATION = re.compile(r"\b(?:không (?:dành|phù hợp|dùng|nên dùng)|tránh|trừ)\b")


def infer_skin_types(text) -> list[str]:
    """Loại da được NÊU RÕ trong văn bản (thường là tên sản phẩm). Mệnh đề có phủ định thì bỏ."""
    found = set()
    for clause in re.split(r"[.;\n,()]", _norm(text).lower()):
        if _NEGATION.search(clause):
            continue
        found |= {skin for skin, pattern in _SKIN_RULES if re.search(pattern, clause)}
    return [s for s in SKIN_TYPES if s in found]


# Hoạt chất: tên chuẩn <- mẫu tìm trong INCI / main_ingredients
ACTIVES = [
    ("Niacinamide", r"\bniacinamide\b|\bvitamin b3\b"),
    ("Hyaluronic Acid", r"\bhyaluron\w*|\bsodium hyaluronate\b|\baxit hyaluronic\b"),
    ("Salicylic Acid (BHA)", r"\bsalicylic acid\b|\baxit salicylic\b|\bbha\b|\bbetaine salicylate\b"),
    ("AHA", r"\bglycolic acid\b|\blactic acid\b|\bmandelic acid\b|\baha\b"),
    ("PHA", r"\bgluconolactone\b|\blactobionic acid\b|\bpha\b"),
    ("Retinol", r"\bretinol\b|\bretinal\b|\bretinyl \w+|\bhydroxypinacolone retinoate\b|\bretinoid\b"),
    ("Vitamin C", r"\bascorbic acid\b|\bascorbyl \w+|\b\w*ascorbate\b|\bvitamin c\b"),
    ("Ceramide", r"\bceramide\w*"),
    ("Centella Asiatica", r"\bcentella\b|\bmadecassoside\b|\basiaticoside\b|\brau má\b|\bcica\b"),
    ("Panthenol (Vitamin B5)", r"\bpanthenol\b|\bvitamin b5\b"),
    ("Tranexamic Acid", r"\btranexamic acid\b"),
    ("Arbutin", r"\b(?:alpha-)?arbutin\b"),
    ("Peptide", r"\b\w*peptide\w*"),
    ("Zinc PCA", r"\bzinc (?:pca|gluconate|sulfate)\b"),
    ("Zinc Oxide", r"\bzinc oxide\b"),
    ("Titanium Dioxide", r"\btitanium dioxide\b"),
    ("Tea Tree", r"\btea tree\b|\bmelaleuca alternifolia\b|\btràm trà\b"),
    ("Green Tea", r"\bgreen tea\b|\bcamellia sinensis\b|\btrà xanh\b"),
    ("PDRN", r"\bpdrn\b|\bsodium dna\b"),
    ("Allantoin", r"\ballantoin\b"),
    ("Squalane", r"\bsqualane\b"),
    ("Collagen", r"\b\w*collagen\b"),
    ("Azelaic Acid", r"\bazelaic acid\b|\bazeloyl\b|\bazeclair\b"),
    ("Bakuchiol", r"\bbakuchiol\b"),
    ("Kojic Acid", r"\bkojic acid\b"),
    ("Glutathione", r"\bglutathione\b"),
    ("Snail Mucin", r"\bsnail (?:secretion|mucin)\b|\bốc sên\b"),
    ("Vitamin E", r"\btocopher\w*|\bvitamin e\b"),
    ("Caffeine", r"\bcaffeine\b"),
    ("Biotin", r"\bbiotin\b"),
    ("Zinc Pyrithione", r"\bzinc pyrithione\b"),
    ("Ketoconazole", r"\bketoconazole\b"),
    ("Piroctone Olamine", r"\bpiroctone olamine\b"),
]
_ACTIVE_RE = [(name, re.compile(pattern, re.IGNORECASE)) for name, pattern in ACTIVES]


def _actives_with_position(text: str) -> list[tuple[int, str]]:
    hits = []
    for name, pattern in _ACTIVE_RE:
        m = pattern.search(text)
        if m:
            hits.append((m.start(), name))
    return sorted(hits)


def extract_actives(*texts, limit: int = 6) -> list[str]:
    """Hoạt chất đã biết theo thứ tự xuất hiện (bảng INCI xếp theo hàm lượng giảm dần)."""
    joined = " , ".join(_norm(t) for t in texts if _norm(t))
    return [name for _, name in _actives_with_position(joined)][:limit]


def _split_list(text: str) -> list[str]:
    return [p.strip(" .") for p in re.split(r",\s*(?![^()]*\))", text) if p.strip(" .")]


_MARKETING = re.compile(r"\b(?:công nghệ|hệ thống|technology|complex|phức hợp|hoạt chất làm sạch)\b", re.IGNORECASE)


def canonical_ingredients(value) -> list[str]:
    """Chuẩn hoá `main_ingredients` có sẵn: mục chứa hoạt chất đã biết -> tên chuẩn (dùng chung node); mục khác giữ
    nguyên, trừ cụm quảng cáo ("Công nghệ ...", "Hệ thống cấp ẩm ...") không phải tên thành phần."""
    out = []
    for item in _split_list(re.sub(r"\s+", " ", _norm(value)).strip()):
        names = [name for _, name in _actives_with_position(item)]
        if names:
            out.extend(names)
        elif not _MARKETING.search(item) and len(item) <= 60:
            out.append(item)
    return _dedup(out)


# Thành phần khách hay muốn TRÁNH
# Đọc từ bảng thành phần đầy đủ (INCI). (nhãn, mẫu trên một MỤC của bảng, khớp nguyên mục?, cách khách gọi).
# "Cồn" theo nghĩa ghi nhãn mỹ phẩm là cồn khô (Alcohol, Alcohol Denat., Ethanol, Isopropyl Alcohol): khớp NGUYÊN mục, nên cồn béo
# (Cetyl / Cetearyl / Stearyl Alcohol — chất làm mềm) không bị tính là cồn.
AVOIDABLE = [
    ("Cồn", r"alcohol(?: denat\.?)?|denatured alcohol|sd alcohol[\w -]*|ethanol|ethyl alcohol|isopropyl alcohol", True,
     r"cồn|(?<!yl )alcohol|ethyl alcohol|isopropyl alcohol|ethanol"),      # "cetyl alcohol" là cồn béo: lọc theo tên thành phần
    ("Hương liệu", r"fragrance|parfum|perfume|hương liệu", False, r"hương liệu|fragrance|parfum|mùi thơm nhân tạo"),
    ("Paraben", r"paraben", False, r"paraben"),
    ("Sulfate", r"(?:sodium|ammonium) (?:lauryl|laureth) sulfate", False, r"sulfate|sulphate|\bsles?\b"),
    ("Silicone", r"methicone|siloxane|silicone", False, r"silicon"),
    ("Dầu khoáng", r"mineral oil|paraffinum liquidum", False, r"dầu khoáng|mineral oil"),
]
_AVOIDABLE_RE = [(tag, re.compile(pattern, re.IGNORECASE), whole, re.compile(asked, re.IGNORECASE))
                 for tag, pattern, whole, asked in AVOIDABLE]


def contains_flags(full_ingredients) -> list[str] | None:
    """Các nhóm thành phần hay bị tránh mà sản phẩm CÓ chứa, theo bảng thành phần đầy đủ. None = nguồn không có bảng thành phần
    nên không kết luận được (khác với [] = có bảng thành phần và không chứa nhóm nào)."""
    text = _norm(full_ingredients)
    if not text or text.lower() == "nan":
        return None
    items = [re.sub(r"\([^)]*\)", "", item).strip(" .*").lower() for item in re.split(r"[,;•\n]", text)]
    return [tag for tag, pattern, whole, _ in _AVOIDABLE_RE
            if any((pattern.fullmatch(item) if whole else pattern.search(item)) for item in items if item)]


def avoidable_for_query(text: str) -> str | None:
    """Cách khách gọi ("cồn", "alcohol", "hương liệu") -> nhãn trong AVOIDABLE; không ứng với nhãn nào thì None."""
    return next((tag for tag, _, _, asked in _AVOIDABLE_RE if asked.search(_norm(text))), None)


# Công dụng
# Từ vựng CÓ KIỂM SOÁT: mỗi nhãn ngắn, dùng chung cho nhiều sản phẩm (nút Benefit của đồ thị). (nhãn, mẫu trong văn bản, các
# ngành được mang nhãn — None = mọi ngành). Giới hạn ngành vì cùng một chữ có nghĩa khác nhau: kem che khuyết điểm "che quầng
# thâm" không phải "Mờ thâm"; "nâng tông" của kem nền là hiệu ứng trang điểm, không phải dưỡng sáng da.
MAKEUP, FACE, BODY, HAIR, PERSONAL = "Trang Điểm", "Chăm Sóc Da Mặt", "Chăm Sóc Cơ Thể", "Chăm Sóc Tóc Và Da Đầu", "Chăm Sóc Cá Nhân"
_SKIN = {FACE, BODY}      # nhãn chăm sóc da: không gắn cho đồ vệ sinh / răng miệng ("se khít", "làm dịu nướu" là nghĩa khác)
BENEFIT_RULES = [
    ("Làm sạch", r"làm sạch|sạch sâu|loại bỏ bụi bẩn", None),
    ("Tẩy trang", r"tẩy trang|lấy sạch lớp trang điểm", None),
    ("Dưỡng ẩm", r"dưỡng ẩm|cấp ẩm|giữ ẩm|khóa ẩm|khoá ẩm|cấp nước|(?:cung cấp|bổ sung|duy trì)[^.;\n]{0,12}độ ẩm", None),
    # "loại bỏ dầu thừa" của sữa rửa mặt là làm sạch, không phải kiềm dầu
    ("Kiềm dầu", r"kiềm dầu|kiểm soát (?:lượng )?(?:dầu|bã nhờn|nhờn)|hút dầu|thấm dầu|(?:giảm|hạn chế|kiểm soát) (?:bóng )?(?:dầu|nhờn)", None),
    ("Giảm mụn", r"(?:giảm|ngừa|trị|ngăn|cải thiện|làm xẹp|gom côi|dán|hút) mụn|mụn (?:ẩn|đầu đen|cám|viêm)|dịch mụn|(?:sưng tấy|làm dịu|giảm viêm)[^.;\n]{0,12}mụn|\bacne\b", _SKIN),
    ("Mờ thâm", r"mờ (?:các )?(?:vết )?thâm|giảm thâm|vết thâm|thâm (?:mụn|nám|sạm)|quầng thâm|đốm nâu|\bnám\b|tàn nhang|sắc tố", _SKIN),
    # chỉ câu nói làm mờ / cải thiện sẹo ĐÃ CÓ; "giảm nguy cơ để lại sẹo" là phòng ngừa nên không gắn nhãn
    ("Mờ sẹo", r"mờ[^.;\n]{0,15}sẹo|(?:giảm|cải thiện|làm đầy|làm lành|chữa lành|làm dịu)(?:(?!nguy cơ|rủi ro|để lại)[^.;\n]){0,35}sẹo"
               r"|làm đầy[^.;\n]{0,15}lõm", _SKIN),
    ("Làm sáng da", r"sáng da|dưỡng sáng|làm sáng|đều màu da|dưỡng trắng|(?<!răng )trắng sáng|trắng hồng|xỉn màu", _SKIN),
    ("Chống nắng", r"chống nắng|\bspf\s?\d+|tia uv", None),
    ("Phục hồi da", r"phục hồi|hàng rào|tái tạo (?:tế bào|da)", _SKIN),
    ("Làm dịu da", r"làm dịu|xoa dịu(?! tâm trạng| tinh thần)|giảm kích ứng|giảm đỏ|mẩn đỏ", _SKIN),
    ("Chống lão hoá", r"lão hóa|lão hoá|nếp nhăn|đàn hồi|săn chắc", _SKIN),
    # "thông thoáng / làm sạch lỗ chân lông" không phải se khít
    ("Se khít lỗ chân lông", r"se khít|se nhỏ|thu nhỏ[^.;\n]{0,20}lỗ chân lông|lỗ chân lông[^.;\n]{0,15}(?:se|thu) nhỏ", _SKIN),
    ("Tẩy tế bào chết", r"tế bào chết|tẩy da chết", _SKIN | {HAIR}),
    ("Ngăn rụng tóc", r"rụng tóc|gãy rụng|(?:giảm|ngăn|hạn chế)[^.;\n]{0,15}rụng|mọc tóc", {HAIR}),
    ("Giảm gàu", r"\bgàu\b", {HAIR}),
    ("Phục hồi tóc hư tổn", r"hư tổn|chẻ ngọn|khô xơ|phục hồi", {HAIR}),
    ("Suôn mượt", r"suôn mượt|mềm mượt|óng mượt|bóng mượt|mượt mà|mượt tóc|tóc mượt|dễ chải|vào nếp", {HAIR}),
    ("Bồng bềnh", r"bồng bềnh|phồng chân tóc|tơi phồng", {HAIR}),
    ("Lưu hương lâu", r"lưu hương|thơm lâu|lưu lại hương", {BODY, HAIR, PERSONAL}),
    ("Khử mùi", r"khử mùi|ngăn mùi|mùi cơ thể|mùi hôi", {BODY, PERSONAL}),
    ("Trắng răng", r"trắng răng|sáng răng|răng trắng", {PERSONAL}),
    ("Thơm miệng", r"hơi thở|thơm miệng|hôi miệng", {PERSONAL}),
    ("Lâu trôi", r"lâu trôi|lâu phai|bền màu|chống trôi|bám màu|bám lâu|giữ màu", {MAKEUP}),
    ("Che phủ khuyết điểm", r"che phủ|che khuyết điểm|che mờ|che đi|mờ[^.;\n]{0,25}khuyết điểm", {MAKEUP}),
    ("Lên màu chuẩn", r"lên màu|chuẩn màu|sắc tố cao", {MAKEUP}),
    ("Mịn lì", r"\blì\b|\bmatte\b|mịn lì", {MAKEUP}),
    ("Căng bóng", r"căng bóng|căng mọng|\bglow\b|\bglossy\b", {MAKEUP}),
    ("Bắt sáng", r"bắt sáng|\bnhũ\b|lấp lánh|ánh kim", {MAKEUP}),
    ("Nâng tông", r"nâng tông|nâng tone|tone[- ]?up", {MAKEUP}),
    ("Dày và cong mi", r"dày mi|cong mi|dài mi|tơi mi|làm (?:dày|cong|dài) (?:hàng )?mi|mi (?:dài|cong|dày|tơi)", {MAKEUP}),
    ("Dưỡng môi", r"dưỡng môi|môi mềm|môi khô", None),
    ("Thấm hút tốt", r"thấm hút", None),
]
BENEFIT_TAGS = [tag for tag, _, _ in BENEFIT_RULES] + ["Chống nước"]
_BENEFIT_RE = [(tag, re.compile(pattern, re.IGNORECASE), groups) for tag, pattern, groups in BENEFIT_RULES]
_BULLET = re.compile(r"^\s*(?:⇒|→|•|✓|✔|\+|\*|-)\s*")
# Nhãn dễ dính nhầm từ câu mô tả ("làm sạch cả kem chống nắng"): chỉ nhận khi đúng loại sản phẩm hoặc tên nói rõ
TAG_GUARDS = {
    "Chống nắng": ({"Kem chống nắng", "Phấn nước / Cushion", "Kem lót", "Kem nền"}, r"chống nắng|\bspf\b|\bsun\b"),
    "Tẩy trang": ({"Tẩy trang"}, r"tẩy trang|micellar|cleansing (?:oil|water|balm)"),
    "Thấm hút tốt": ({"Băng vệ sinh", "Khăn giấy / Bông", "Dụng cụ trang điểm"}, None),
}
# Dụng cụ / phụ kiện không có công dụng mỹ phẩm: cọ "che khuyết điểm" không che khuyết điểm -> chỉ xét nhãn có chặn theo loại
_TOOL_CATEGORY = re.compile(r"^(Dụng cụ|Phụ kiện|Dao cạo)")
# Công dụng chính là bản chất của loại sản phẩm (sữa rửa mặt thì làm sạch) — không cần văn bản nói lại
CATEGORY_TAGS = {
    "Sữa rửa mặt": ("Làm sạch",), "Tẩy trang": ("Tẩy trang", "Làm sạch"), "Kem chống nắng": ("Chống nắng",),
    "Tẩy tế bào chết da mặt": ("Tẩy tế bào chết",), "Tẩy tế bào chết cơ thể": ("Tẩy tế bào chết",),
    "Tẩy tế bào chết môi": ("Tẩy tế bào chết",), "Tẩy tế bào chết da đầu": ("Tẩy tế bào chết",),
    "Khử mùi": ("Khử mùi",), "Trị mụn / Miếng dán mụn": ("Giảm mụn",), "Son dưỡng môi": ("Dưỡng môi",),
    "Kem dưỡng da mặt": ("Dưỡng ẩm",), "Dưỡng thể": ("Dưỡng ẩm",), "Kem tay / chân": ("Dưỡng ẩm",),
    "Sữa tắm": ("Làm sạch",), "Dầu gội": ("Làm sạch",), "Che khuyết điểm": ("Che phủ khuyết điểm",),
}


def benefit_tags(*texts, name: str = "", category: str | None = None, group: str | None = None) -> list[str]:
    """Nhãn công dụng chuẩn (dùng chung giữa các sản phẩm) theo từ khoá trong `name` + `texts`."""
    joined = " ".join(_norm(t) for t in (name, *texts)).lower()
    if not joined.strip():
        return []
    tags = list(CATEGORY_TAGS.get(category, ()))
    tool = bool(category and _TOOL_CATEGORY.match(category))
    for tag, pattern, groups in _BENEFIT_RE:
        if not pattern.search(joined):
            continue
        if groups is not None and group is not None and group not in groups:
            continue
        guard = TAG_GUARDS.get(tag)
        if tool and not guard:
            continue
        if guard and category is not None:
            categories, name_pattern = guard
            if category not in categories and not (name_pattern and re.search(name_pattern, _norm(name), re.IGNORECASE)):
                continue
        tags.append(tag)
    return _dedup(tags)


def benefit_tags_for_query(text: str) -> list[str]:
    """Nhãn chuẩn ứng với cách khách / model gọi một công dụng ("cấp ẩm" -> Dưỡng ẩm, "thâm" -> Mờ thâm): cùng bộ mẫu dùng
    để gắn nhãn sản phẩm, nên lọc theo công dụng khớp đúng nhãn thay vì dò chữ trong câu mô tả."""
    low = _norm(text).lower().strip()
    if not low:
        return []
    if _WATER_RESISTANT.search(low):
        return ["Chống nước"]
    tags = ([t for t in BENEFIT_TAGS if t.lower() == low] or [tag for tag, pattern, _ in _BENEFIT_RE if pattern.search(low)]
            or _dedup(tag for word, tag in _KEYWORD_RE if word.search(low)) or [t for t in BENEFIT_TAGS if low in t.lower()])
    if "Mờ sẹo" in tags:                    # khách hỏi "mờ thâm sẹo": lọc theo sẹo (nhãn hẹp hơn), không trả mọi sản phẩm mờ thâm
        tags = [t for t in tags if t != "Mờ thâm"]
    # Câu nói rõ là cho tóc hay cho da thì bỏ nhãn của bên kia ("phục hồi tóc" không phải Phục hồi da)
    if _HAIR_WORD.search(low):
        tags = [t for t in tags if _TAG_GROUPS.get(t) is None or HAIR in _TAG_GROUPS[t]]
    elif _SKIN_WORD.search(low):
        tags = [t for t in tags if _TAG_GROUPS.get(t) != {HAIR}]
    return tags


_TAG_GROUPS = {tag: groups for tag, _, groups in BENEFIT_RULES}
_HAIR_WORD = re.compile(r"\btóc\b|da đầu")
_SKIN_WORD = re.compile(r"\bda\b|\bmặt\b")


# Từ khoá ngắn trong lời khách, dùng khi không mẫu gắn nhãn nào khớp ("trị thâm", "sạch mụn", "trắng da", "tóc rụng nhiều")
QUERY_KEYWORDS = {"sẹo": "Mờ sẹo", "thâm": "Mờ thâm", "mụn": "Giảm mụn", "ẩm": "Dưỡng ẩm", "trắng": "Làm sáng da", "sáng": "Làm sáng da",
                  "kích ứng": "Làm dịu da", "dịu": "Làm dịu da", "nhờn": "Kiềm dầu", "bóng dầu": "Kiềm dầu", "đổ dầu": "Kiềm dầu",
                  "lão": "Chống lão hoá", "nhăn": "Chống lão hoá", "rụng": "Ngăn rụng tóc", "nắng": "Chống nắng",
                  "trôi": "Lâu trôi", "khuyết điểm": "Che phủ khuyết điểm", "lỗ chân lông": "Se khít lỗ chân lông",
                  "mượt": "Suôn mượt", "mềm môi": "Dưỡng môi", "che": "Che phủ khuyết điểm", "thơm": "Lưu hương lâu",
                  "tone": "Nâng tông"}
_KEYWORD_RE = [(re.compile(rf"\b{re.escape(key)}\b"), tag) for key, tag in QUERY_KEYWORDS.items()]   # nguyên từ: "tone" không khớp "toner"

# Nhu cầu HẸP nằm trong hai nhãn rộng "Mờ thâm" và "Giảm mụn" (mỗi dòng là các cách gọi của một nhu cầu): khách hỏi đúng nhu cầu nào
# thì chỉ tìm trong các sản phẩm có nêu đúng cụm đó ở tên / điểm nổi bật, thay vì mọi sản phẩm mang nhãn rộng
NARROW_NEEDS = [("nám", "tàn nhang"), ("quầng thâm", "thâm mắt"), ("mụn ẩn",), ("mụn đầu đen", "đầu đen"),
                ("mụn lưng", "mụn cơ thể", "mụn ngực")]
_NARROW_RE = [(need, re.compile(r"\b(?:" + "|".join(need) + r")\b")) for need in NARROW_NEEDS]


def narrow_need(text: str) -> tuple[str, ...] | None:
    """Các cách gọi của nhu cầu hẹp có trong `text` ("kem trị nám" -> ("nám", "tàn nhang")); None khi không nêu nhu cầu nào."""
    low = _norm(text).lower()
    return next((need for need, pattern in _NARROW_RE if pattern.search(low)), None)


# Chống nước / chịu nước thường chỉ nằm trong ĐOẠN MÔ TẢ (không ở gạch đầu dòng) -> xét riêng trên toàn văn bản,
# chỉ cho kem chống nắng và đồ trang điểm (máy sấy "chống nước" không phải công dụng mỹ phẩm)
_WATER_RESISTANT = re.compile(r"(?<!không )(?:chống nước|kháng nước|chịu nước)|water[\s-]?(?:proof|resist\w*)|"
                              r"không (?:bị )?trôi khi (?:bơi|ra mồ hôi|đổ mồ hôi|gặp nước|tiếp xúc (?:với )?nước)", re.IGNORECASE)


def water_resistant(*texts, category: str | None = None, group: str | None = None) -> bool:
    if category != "Kem chống nắng" and group != "Trang Điểm":
        return False
    return any(_WATER_RESISTANT.search(_norm(t)) for t in texts if t)


def bullet_lines(text) -> str:
    """Chỉ các dòng gạch đầu dòng (nơi nguồn liệt kê công dụng) — ít nhiễu hơn đoạn văn quảng cáo."""
    return "\n".join(line for line in _norm(text).split("\n") if _BULLET.match(line))


def _shorten(text: str, limit: int = 120) -> str:
    if len(text) <= limit:
        return text
    cut = text[:limit]
    space = cut.rfind(" ")
    return cut[:space] if space > limit // 2 else cut


def benefit_bullets(text) -> list[str]:
    """Các câu công dụng của nguồn, NGUYÊN VĂN và đủ hết ('⇒ Tiêu đề: chi tiết' giữ cả hai phần). Nguồn viết thành đoạn văn,
    không gạch đầu dòng, thì lấy ba câu đầu của đoạn đó. Dấu ';' đổi thành ',' vì cột `highlights` ngăn các câu bằng ';'."""
    lines = [_BULLET.sub("", line) for line in _norm(text).split("\n") if _BULLET.match(line)]
    if not lines:
        lines = re.split(r"(?<=[.!?])\s+", re.sub(r"\s+", " ", _norm(text)).strip())[:3]
    items = (_shorten(line.strip().rstrip(".").replace(";", ",").strip(), 300) for line in lines)
    return _dedup(item for item in items if len(item) >= 4)


def join_benefits(tags: list[str]) -> str | None:
    """Cột `benefits`: CHỈ nhãn chuẩn (mỗi nhãn là một nút Benefit dùng chung của đồ thị), ngăn bằng "; "."""
    items = _dedup(tags)
    return "; ".join(items) if items else None


def highlights(bullets: list[str], tags: list[str], variant_names=None) -> str | None:
    """Cột `highlights`: điểm nổi bật của RIÊNG sản phẩm (văn bản để đọc / tìm ngữ nghĩa, không thành nút đồ thị). Bỏ dòng
    trùng nhãn chuẩn và dòng chỉ là tên phân loại / màu ("Mint Green Color")."""
    variants = [v.strip().lower() for v in str(variant_names or "").split("|") if len(v.strip()) >= 3]
    known = {t.lower() for t in tags}

    def only_a_variant(item: str) -> bool:
        return any(v in item and len(item) <= len(v) + 8 for v in variants)

    items = [b for b in _dedup(bullets) if b.lower() not in known and not only_a_variant(b.lower())]
    return "; ".join(items) if items else None


# Dung tích / quy cách
_VOLUME = re.compile(r"(\d+(?:[.,]\d+)?)\s?(ml|gr|g|kg|l|miếng|viên|cái|tờ|pcs)\b", re.IGNORECASE)
_COUNT_UNITS = {"miếng", "viên", "cái", "tờ", "pcs"}


def extract_volume(*texts) -> str | None:
    for text in texts:
        m = _VOLUME.search(_norm(text))
        if m:
            number, unit = m.group(1).replace(",", "."), m.group(2).lower()
            unit = "g" if unit == "gr" else unit
            return f"{number} {unit}" if unit in _COUNT_UNITS else f"{number}{unit}"
    return None


_VOLUME_LABEL = re.compile(r"(?:dung tích|trọng lượng|khối lượng|thể tích|quy cách|đóng gói)\s*[:：]?\s*([^\n]{1,60})",
                           re.IGNORECASE)


def labelled_volume(text) -> str | None:
    """Dung tích chỉ khi đứng sau nhãn rõ ràng ('Dung tích: 200ml') — tránh bắt nhầm số trong câu mô tả."""
    for m in _VOLUME_LABEL.finditer(_norm(text)):
        found = extract_volume(m.group(1))
        if found:
            return found
    return None


# Chỉ số giả lập
def synth_reviews(sold: int, rng: Random) -> tuple[float | None, int, int]:
    """(rating, review_count, qa_count) GIẢ LẬP từ lượng bán thật: chưa bán -> chưa có đánh giá."""
    sold = max(int(sold or 0), 0)
    if sold == 0:
        return None, 0, 0
    reviews = max(1, round(sold * rng.uniform(0.03, 0.10)))
    rating = round(min(5.0, max(3.8, rng.gauss(4.55 + 0.1 * math.log10(1 + sold), 0.22))), 1)
    qa = round(reviews * rng.uniform(0.1, 0.4))
    return rating, reviews, qa
