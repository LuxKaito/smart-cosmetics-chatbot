"""Kiểm dữ kiện câu trả lời của chatbot TRỰC TIẾP trên PostgreSQL (bảng products, product_variants) — độc lập với tool và
Cypher của chatbot, để một lỗi trong tool không "đúng cả hai phía".

- Sản phẩm được nêu: tên sản phẩm trong catalog xuất hiện trong câu trả lời — tên đầy đủ, tên bỏ ghi chú / dung tích ở cuối,
  hoặc phần đầu của tên (trợ lý hay viết gọn) khi phần đầu đó đủ dài. Phần đầu trùng với vài sản phẩm anh em (tối đa
  MAX_SIBLINGS) thì được tính là "một trong các sản phẩm đó". Trùng chồng nhau thì giữ khớp dài nhất.
- Giá: mọi số tiền nằm sau tên một sản phẩm (tới trước tên sản phẩm kế tiếp) phải là giá bán / giá gốc của sản phẩm đó hoặc
  của một phân loại. Bỏ qua số tiền đi sau các từ chỉ ngân sách, mức tiết kiệm hay tổng tiền ("dưới", "tiết kiệm", "tổng"...).
- Tên lạ: đoạn in đậm có tên một thương hiệu của catalog nhưng không khớp sản phẩm nào -> nghi là tên sản phẩm bịa.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from difflib import SequenceMatcher
from functools import lru_cache

import psycopg

from chatbot.seeding.enrich import avoidable_for_query, contains_flags
from evals.graders import norm

MONEY = re.compile(r"(\d{1,3}(?:[.,]\d{3})+|\d{2,7})\s*(đ|₫|vnđ|vnd|đồng|k|nghìn|ngàn)(?![a-zà-ỹ])"
                   r"(?!\s*(lượt|người|khách|lần|đơn|sản phẩm|gold|karat))", re.IGNORECASE)   # "200 nghìn lượt mua", "24K Gold"
NOT_A_PRICE = re.compile(r"(dưới|trên|tầm|khoảng|ngân sách|tối đa|tối thiểu|không quá|từ|đến|tiết kiệm|giảm|rẻ hơn|chênh|tổng|"
                         r"cộng|thêm|chỉ còn chênh|mỗi tháng|freeship|miễn phí|đơn từ|hoá đơn|hóa đơn|\d\s*(?:đ|₫|k)\s*[-–])\s*[:~≈]?\s*\**\s*$", re.IGNORECASE)
QUANTITY = re.compile(r"(?:\bx\s*|số lượng:?\s*)(\d{1,2})\b", re.IGNORECASE)
TOTAL_WORDS = re.compile(r"tổng|tạm tính|thành tiền|phí (giao|vận chuyển|ship)|voucher|mã giảm"
                         r"|^[\s\-*+•]*(giảm giá|thanh toán|chiết khấu)\b", re.IGNORECASE)    # nhãn dòng đơn hàng "- **Giảm giá:**"
TRAILING_NOTE = re.compile(r"\s*(\(.*\)|\d+(?:[.,]\d+)?\s*(ml|g|gr|gram|miếng|viên|cái|kg|l)\b.*)$", re.IGNORECASE)
MIN_SHORT = 18                    # tên rút gọn phải còn ít nhất chừng này ký tự (đã chuẩn hoá) mới được dùng để khớp
MIN_PREFIX = 24                   # phần đầu tên (cắt theo từ) phải dài ít nhất chừng này ký tự
MAX_SIBLINGS = 3                  # phần đầu khớp nhiều sản phẩm hơn thế thì không dùng (quá chung, ví dụ "kem chống nắng ...")
COMMON_WORD = 25                  # chữ có trong hơn chừng này tên sản phẩm là chữ chung ("kem", "da", "dành", "cho"...)
MIN_TAIL = 14                     # phần đuôi tên (bỏ chữ chung ở đầu) phải dài ít nhất chừng này ký tự


@dataclass
class Product:
    pid: str
    name: str
    brand: str
    category: str
    categories: str                # mọi cấp danh mục, để kiểm "loại"
    skin_type: str
    origin: str
    ingredients: str               # thành phần chính + đầy đủ, đã chuẩn hoá
    sale: int | None
    in_stock: bool
    prices: set[int] = field(default_factory=set)
    variants: list[tuple[str, int | None]] = field(default_factory=list)
    options: dict[str, tuple[int | None, bool]] = field(default_factory=dict)   # phân loại (option1) -> (giá bán, còn hàng)
    benefits: tuple[str, ...] = ()         # nhãn công dụng chuẩn
    about: str = ""                        # tên + điểm nổi bật, để kiểm sản phẩm có nêu một nhu cầu cụ thể không
    contains: list[str] | None = None      # nhóm thành phần hay bị tránh có trong bảng thành phần đầy đủ; None = không có bảng

    @property
    def min_price(self) -> int | None:
        options = [p for _, p in self.variants if p] + ([self.sale] if self.sale else [])
        return min(options) if options else None


@dataclass
class Catalog:
    products: dict[str, Product]
    keys: list[tuple[str, tuple[str, ...]]]    # (tên / phần đầu tên đã chuẩn hoá, các pid khớp) — dài trước
    brands: set[str]
    words: dict[str, frozenset[str]] = field(default_factory=dict)   # chữ trong tên từng sản phẩm, tính khi cần
    common: set[str] = field(default_factory=set)                      # chữ có trong hơn COMMON_WORD tên sản phẩm
    full_names: set[str] = field(default_factory=set)                  # tên đầy đủ đã chuẩn hoá (không gồm phần đầu / đuôi)

    def name_words(self) -> dict[str, frozenset[str]]:
        if not self.words:
            self.full_names.update(norm(p.name) for p in self.products.values())
            self.words.update({pid: frozenset(norm(p.name).split()) for pid, p in self.products.items()})
            counts: dict[str, int] = {}
            for ws in self.words.values():
                for w in ws:
                    counts[w] = counts.get(w, 0) + 1
            self.common.update(w for w, n in counts.items() if n > COMMON_WORD)
        return self.words


# "**Chọn Make P:rem**", "**Chọn DrCeutics Gentle Olive nếu:**" là lời khuyên: bỏ chữ dẫn ở đầu / cuối trước khi so tên
ADVICE = re.compile(r"^(nen )?(chon|dung|mua|thu|uu tien|voi) | (neu|khi)$")
GROUP_HEAD = re.compile(r"^(cac|nhung|mot so) ")                 # "**Các sản phẩm băng vệ sinh Laurier**": cả một dòng hàng, không phải tên
NAME_END = re.compile(r"\(|:\s|:$")                               # tên dừng ở "(giá...)" hay "Tên:" — "P:rem" vẫn là tên


@lru_cache(maxsize=1)
def load_catalog(pg_uri: str) -> Catalog:
    products: dict[str, Product] = {}
    with psycopg.connect(pg_uri) as conn:
        for r in conn.execute("""SELECT product_id, product_name_vn, brand, category, category_level_1, category_level_2,
                                        category_level_3, category_level_4, skin_type, origin, main_ingredients,
                                        full_ingredients, sale_price, original_price, stock_quantity, benefits, highlights
                                 FROM products WHERE is_active""").fetchall():
            pid, name, brand, cat, c1, c2, c3, c4, skin, origin, main_ing, full_ing, sale, orig, stock, benefits, highlights = r
            prices = {int(x) for x in (sale, orig) if x}
            products[pid] = Product(pid, name, brand or "", cat or "", " | ".join(x for x in (cat, c1, c2, c3, c4) if x),
                                    skin or "", origin or "", norm(f"{main_ing or ''} {full_ing or ''}"),
                                    int(sale) if sale else None, bool(stock and stock > 0), prices,
                                    benefits=tuple(b.strip() for b in (benefits or "").split(";") if b.strip()),
                                    about=f"{name} | {highlights or ''}", contains=contains_flags(full_ing))
        for pid, title, sale, orig, option, available in conn.execute(
                "SELECT product_id, variant_title, sale_price, original_price, option1, available FROM product_variants "
                "ORDER BY product_id, variant_id").fetchall():
            if pid in products:
                products[pid].prices |= {int(x) for x in (sale, orig) if x}
                products[pid].variants.append((title or "", int(sale) if sale else None))
                if option:
                    products[pid].options[option] = (int(sale) if sale else None, bool(available))
    exact: dict[str, set[str]] = {}
    prefix: dict[str, set[str]] = {}
    df: dict[str, int] = {}
    for p in products.values():
        for w in set(norm(p.name).split()):
            df[w] = df.get(w, 0) + 1
    for p in products.values():
        full = norm(p.name)
        exact.setdefault(full, set()).add(p.pid)
        short = norm(TRAILING_NOTE.sub("", p.name))
        if short != full and len(short) >= MIN_SHORT:
            exact.setdefault(short, set()).add(p.pid)
        words = full.split()
        brand = set(norm(p.brand).split())

        def is_brand(w: str, brand: set[str] = brand) -> bool:           # "johnsons" (Johnson's) thuộc hãng "Johnson & Johnson"
            return any(w.startswith(b) for b in brand if len(b) >= 3) or w in brand

        for k in range(1, len(words)):
            head = " ".join(words[:k])
            # phần đầu chỉ gồm chữ chung ("kem chong nang danh cho da") là câu văn thường, không phải tên rút gọn; phần đầu chưa tới
            # tên hãng ("Tẩy Tế Bào Chết Kiểm Soát ..." trùng câu "Công dụng: tẩy tế bào chết, kiểm soát dầu") cũng là câu văn
            if len(head) >= MIN_PREFIX and any(df[w] <= COMMON_WORD for w in words[:k]) and any(map(is_brand, words[:k])):
                prefix.setdefault(head, set()).add(p.pid)
        # phần đuôi sau các chữ chung ở đầu ("Bông Tẩy Trang Jomi Cotton Pads" -> "jomi cotton pads"): trợ lý hay bỏ tên loại.
        # Tên hãng của chính sản phẩm luôn là chữ riêng, dù hãng có nhiều sản phẩm ("Mặt Nạ Dưỡng Sáng Da Colorkey Luminous ...")
        for name in {full, short}:
            ws = name.split()
            i = next((j for j, w in enumerate(ws) if df[w] <= COMMON_WORD or is_brand(w)), 0)
            tail = " ".join(ws[i:])
            if i and len(ws) - i >= 3 and len(tail) >= MIN_TAIL:
                prefix.setdefault(tail, set()).add(p.pid)
            # hãng + tên dòng ("Dầu Gội Bưởi Giảm Gãy Rụng Tóc Cocoon Pomelo Shampoo" -> "cocoon pomelo shampoo"): cách gọi gọn hay
            # gặp nhất của cả khách lẫn trợ lý; vẫn chỉ dùng khi trỏ tới tối đa MAX_SIBLINGS sản phẩm (lọc ở dưới)
            b = next((j for j, w in enumerate(ws) if is_brand(w)), None)
            if b and len(ws) - b >= 3 and len(brand_tail := " ".join(ws[b:])) >= MIN_TAIL:
                prefix.setdefault(brand_tail, set()).add(p.pid)
    keys = {k: v for k, v in prefix.items() if len(v) <= MAX_SIBLINGS and k not in exact}
    keys.update(exact)
    ordered = sorted(((k, tuple(sorted(v))) for k, v in keys.items()), key=lambda kv: -len(kv[0]))
    return Catalog(products, ordered, {norm(p.brand) for p in products.values() if p.brand and len(p.brand) >= 3})


def to_vnd(num: str, unit: str) -> int:
    v = int(re.sub(r"[.,]", "", num))
    return v * 1000 if unit.lower() in ("k", "nghìn", "ngàn") else v


def _has_brand(brand: str, words: set[str]) -> bool:
    """Tên viết ra có tên hãng: chữ đầu của hãng ("banila" của "Banila Co") hoặc hãng viết liền ("tiam" của "Tia'm")."""
    b = norm(brand).split()
    return bool(b) and (b[0] in words or "".join(b) in words)


def mentioned(cat: Catalog, answer: str) -> list[tuple[tuple[str, ...], int]]:
    """[(các pid khớp, vị trí trong câu đã chuẩn hoá)] theo thứ tự xuất hiện, mỗi lần nhắc một mục, không chồng lấn. Một mục có
    nhiều pid khi trợ lý viết gọn tới mức chỉ còn phần tên chung của vài sản phẩm anh em."""
    text = norm(answer)
    taken: list[tuple[int, int]] = []
    found: dict[tuple[str, ...], int] = {}
    # tên in đậm bị lược chữ ở giữa ("Sáp Tẩy Trang Banila Co Clean It Zero ... Pore Clarifying"): có tên hãng và mọi chữ đều có
    # trong tên của tối đa MAX_SIBLINGS sản phẩm thì là (một trong) các sản phẩm đó
    names = cat.name_words()
    cells = [c for line in answer.splitlines() if line.lstrip().startswith("|") for c in line.strip().strip("|").split("|")]
    # tên in đậm (tìm từ chỗ của chính nó trở đi: cùng chuỗi đó có thể nằm trong một tên đầy đủ nêu phía trên) và ô bảng so sánh
    spans = [(m.group(1), len(norm(answer[:m.start()]))) for m in re.finditer(r"\*\*(.+?)\*\*", answer)] + [(c, 0) for c in cells]
    for raw, start in spans:
        b = ADVICE.sub("", norm(NAME_END.split(raw)[0]))
        ws = set(b.split())
        # cần ít nhất một chữ riêng (tên hãng, tên dòng): cụm chung "**Kem dưỡng da mặt**" không phải tên sản phẩm. Tên đầy đủ
        # để vòng khoá bên dưới khớp; phần đuôi chung của vài sản phẩm anh em thì khớp theo chữ ở đây (đủ cả các anh em)
        if len(ws) < 3 or len(b) < MIN_TAIL or b in cat.full_names or not ws - cat.common or (pos := text.find(b, start)) < 0:
            continue
        pids = tuple(sorted(pid for pid, nw in names.items() if ws <= nw and _has_brand(cat.products[pid].brand, ws)))
        if not pids or any(pos < e and pos + len(b) > s for s, e in taken):
            continue
        taken.append((pos, pos + len(b)))
        if len(pids) <= MAX_SIBLINGS:
            found.setdefault(pids, pos)
        # nhiều hơn thế: nhắc CẢ DÒNG sản phẩm ("Sữa Tắm Nước Hoa Tesori D'Oriente (các mùi...)") — giữ chỗ để vòng khoá bên
        # dưới không gán nhầm cho vài sản phẩm trùng phần đầu tên; giá trên dòng đó không kiểm với sản phẩm cụ thể nào
    for key, pid in cat.keys:
        start = 0
        while (pos := text.find(key, start)) >= 0:
            end = pos + len(key)
            boundary = (pos == 0 or text[pos - 1] == " ") and (end == len(text) or text[end] == " ")
            if boundary and not any(pos < e and end > s for s, e in taken):
                taken.append((pos, end))
                if not LINE_BEFORE.search(text[max(0, pos - 30):pos]):
                    found.setdefault(pid, pos)
                # "các dòng sữa tắm nước hoa Tesori D'Oriente": cả một dòng hàng, không phải các sản phẩm tình cờ trùng phần đầu
                # tên -> giữ chỗ để khoá ngắn hơn không gán nhầm, nhưng không tính là nêu sản phẩm (giá trên dòng không đối chiếu)
            start = end
    return sorted(found.items(), key=lambda kv: kv[1])


LINE_BEFORE = re.compile(r"\b(?:cac|nhung|mot so) dong(?: san pham)? $")      # "dòng" = cả dòng hàng; "các sản phẩm X" vẫn là X


def _segments(cat: Catalog, answer: str) -> list[tuple[list[str], str]]:
    """Mỗi dòng của câu trả lời kèm các sản phẩm nó nói tới: tên có trên dòng, hoặc sản phẩm của dòng trước nếu dòng này là dòng
    con (gạch đầu dòng / thụt lề: dòng giá, dòng phân loại nằm dưới tên sản phẩm). Đoạn văn thường không thuộc sản phẩm nào."""
    current: list[str] = []
    out = []
    for line in answer.splitlines() or [answer]:
        hits = [pid for group, _ in mentioned(cat, line) for pid in group]
        if hits:
            current = hits
        elif any(len(b) >= 15 and not b.rstrip().endswith(":") for b in re.findall(r"\*\*(.+?)\*\*", line)):
            current = []            # dòng mở đầu bằng một tên in đậm không có trong catalog: giá phía sau không thuộc sản phẩm trước
        elif line[:1] in "-*+•" and any(len(NAME_END.split(b)[0].strip()) >= 15 and MONEY.search(b)
                                        for b in re.findall(r"\*\*(.+?)\*\*", line)):
            current = []            # gạch đầu dòng cấp ngoài "**Tên viết gọn (149.000đ):**" = mục mới (nhãn "**Phân loại:**" không có giá)
        elif line.strip() and not (line[:1].isspace() or line.lstrip()[:1] in "-*+•"):
            current = []            # đoạn văn thường ("Tổng giá trị đơn hàng là 398.000đ"): không gán cho sản phẩm phía trên
        out.append((current, line))
    return out


def check_prices(cat: Catalog, answer: str) -> tuple[int, list[str]]:
    """Các giá sai: số tiền trên dòng nói về sản phẩm nhưng không phải giá bán / giá gốc của sản phẩm hay phân loại nào trong
    các sản phẩm của dòng đó (dòng có nhiều sản phẩm thì chấp nhận giá của bất kỳ sản phẩm nào trên dòng).
    Trả (số giá đã kiểm, các lỗi)."""
    errors, checked = [], 0
    for pids, line in _segments(cat, answer):
        if not pids:
            continue
        allowed = set().union(*(cat.products[p].prices for p in pids))
        if (q := QUANTITY.search(line)):        # dòng đơn hàng "(x2): 678.000đ" = thành tiền số lượng × đơn giá
            allowed |= {int(q.group(1)) * x for x in allowed}
        for m in MONEY.finditer(line):
            if NOT_A_PRICE.search(line[max(0, m.start() - 25):m.start()]) or TOTAL_WORDS.search(line[:m.start()]):
                continue
            value = to_vnd(m.group(1), m.group(2))
            if value < 1000:
                continue
            checked += 1
            if value in allowed:
                continue
            names = " / ".join(cat.products[p].name[:45] for p in pids)
            errors.append(f"giá {value:,}đ không phải giá của '{names}' (giá đúng: "
                          f"{', '.join(f'{x:,}' for x in sorted(allowed)) or 'không có'})")
    return checked, errors


def unknown_names(cat: Catalog, answer: str) -> list[str]:
    """Đoạn in đậm chứa tên thương hiệu của catalog nhưng không giống sản phẩm nào của thương hiệu đó (nghi bịa)."""
    out = []
    names_by_brand: dict[str, list[str]] = {}
    for p in cat.products.values():
        names_by_brand.setdefault(norm(p.brand), []).append(norm(p.name))
    all_names = [n for names in names_by_brand.values() for n in names]
    variant_titles = {norm(title) for p in cat.products.values() for title, _ in p.variants if len(norm(title)) >= 8}
    for bold in re.findall(r"\*\*(.+?)\*\*", answer):
        b = ADVICE.sub("", norm(NAME_END.split(bold)[0]))      # bỏ "(219.000đ):" đi kèm trong phần in đậm
        if (len(b) < 15 or GROUP_HEAD.match(b) or mentioned(cat, bold)
                or any(title in norm(bold) for title in variant_titles)):        # tên phân loại, không phải sản phẩm
            continue
        parts = [norm(x) for x in re.split(r",|\bvà\b|&", bold) if x.strip()]
        if len(parts) > 1 and all(x in cat.brands for x in parts):      # "**Espoir, Make P:rem và Cocoon**" là danh sách hãng
            continue
        brand = next((br for br in cat.brands if re.search(rf"(?<![a-z0-9]){re.escape(br)}(?![a-z0-9])", b)), None)
        if not brand:
            continue
        words = set(b.split())
        # tên rút gọn ("Klairs Unscented Toner") = mọi chữ đều nằm trong tên đầy đủ của một sản phẩm
        if any(b in n or words <= set(n.split()) for n in all_names):
            continue
        best = max((SequenceMatcher(None, b, n).ratio() for n in names_by_brand.get(brand, [])), default=0.0)
        if best < 0.6:
            out.append(bold[:70])
    return out


def satisfies(p: Product, spec: dict) -> list[str]:
    """Lý do sản phẩm KHÔNG thoả tiêu chí khách nêu (rỗng = thoả)."""
    why = []
    if spec.get("category") and not any(norm(c) in norm(p.categories) for c in spec["category"]):
        why.append(f"không thuộc loại {spec['category']}")
    if spec.get("max_price") and (p.min_price or 0) > spec["max_price"]:
        why.append(f"giá {p.min_price:,}đ > {spec['max_price']:,}đ")
    if spec.get("min_price") and (p.sale or 0) < spec["min_price"]:
        why.append(f"giá {p.sale:,}đ < {spec['min_price']:,}đ")
    if spec.get("brand") and norm(spec["brand"]) not in norm(p.brand):
        why.append(f"không phải hãng {spec['brand']}")
    if spec.get("skin") and not any(norm(s) in norm(p.skin_type) for s in spec["skin"]):
        why.append(f"không ghi hợp {spec['skin']}")
    if spec.get("origin") and norm(spec["origin"]) not in norm(p.origin):
        why.append(f"xuất xứ {p.origin or '?'} khác {spec['origin']}")
    if spec.get("with") and not all(norm(x) in p.ingredients for x in spec["with"]):
        why.append(f"không có thành phần {spec['with']}")
    if spec.get("label") and spec["label"] not in p.benefits:
        why.append(f"không mang nhãn công dụng {spec['label']}")
    if spec.get("mentions") and not re.search(spec["mentions"], p.about, re.IGNORECASE):
        why.append(f"tên / điểm nổi bật không nêu {spec['mentions']}")
    for x in spec.get("without", []):
        tag = avoidable_for_query(x)                  # "alcohol" = cồn khô (cồn béo không tính); phải có bảng thành phần mới kết luận
        if (p.contains is None or tag in p.contains) if tag else norm(x) in p.ingredients:
            why.append(f"có (hoặc không rõ có) thành phần {x}")
    return why


def satisfies_any(cat: Catalog, group: tuple[str, ...] | list[str], spec: dict) -> list[str]:
    """Một mục nhắc tới (có thể là vài sản phẩm anh em): thoả nếu có ít nhất một sản phẩm thoả; không thì lý do của sản phẩm đầu."""
    reasons = [satisfies(cat.products[p], spec) for p in group]
    return [] if any(not r for r in reasons) else reasons[0]


def factcheck(cat: Catalog, answer: str) -> dict:
    """products: danh sách mục được nhắc (mỗi mục là list pid), prices_checked, price_errors, unknown_names."""
    groups = [list(g) for g, _ in mentioned(cat, answer)]
    checked, errors = check_prices(cat, answer)
    return {"products": groups, "prices_checked": checked, "price_errors": errors, "unknown_names": unknown_names(cat, answer)}
