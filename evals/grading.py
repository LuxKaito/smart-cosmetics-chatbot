"""Chấm một lượt trả lời theo `checks` của câu (xem `datasets/build_v5.py`) + kiểm dữ kiện trên DB (`factcheck.py`). Tất định,
không gọi model.

Cụm từ mong đợi (cues) khớp theo chuỗi đã chuẩn hoá (không dấu, chữ thường) và KHÔNG được đứng ngay sau từ phủ định: "còn hàng"
không khớp "không còn hàng". Cụm có số khớp nguyên số: "30000" không khớp vào "300000".
"""
from __future__ import annotations

import re

from chatbot.core import shop_settings
from evals.factcheck import MONEY, Catalog, factcheck, satisfies_any
from evals.graders import norm

# "chua" sau khi bỏ dấu vừa là "chưa" (phủ định) vừa là "chứa" ("có chứa X"): chỉ tính phủ định khi có từ đứng giữa ("chưa có X")
NEGATION = re.compile(r"(?:khong|het|ngung|chang|ko)\s+(?:\S+\s+)?$|chua\s+\S+\s+$")
CLAUSE_END = re.compile(r"\n|[;!?]|\.(?!\d)")
# Cách nói tương đương, chấm theo ý chứ không theo chữ. Riêng "chưa có thông tin" có mẫu chung NO_INFO bên dưới.
NO_INFO_CUES = ("chua co thong tin", "khong co thong tin", "chua co du lieu", "khong co du lieu")
SAME_MEANING = ({"chua co": ["chua ghi nhan", "khong ghi nhan", "chua thay", "khong thay"]}
                | {"chua mua": ["chua thay ban tung mua", "chua thay ban mua", "khong thay ban mua"]}
                | {"khong tim thay": ["chua tim thay"]}
                | {"chua co lich": ["chua thay ban co lich", "khong thay ban co lich", "chua thay lich", "khong thay lich",
                                   "chua ghi nhan lich"]}
                | {"chua kinh doanh": ["chua phan phoi", "khong phan phoi", "khong kinh doanh"]}
                | {"tai khoan cua ban": ["cua tai khoan ban"]})       # "lịch sử mua sắm của tài khoản bạn"


def clauses(answer: str) -> str:
    """Chuẩn hoá từng mệnh đề rồi nối bằng " | ": từ phủ định của mệnh đề trước không được tính cho mệnh đề sau."""
    return " | ".join(n for n in (norm(x) for x in CLAUSE_END.split(answer)) if n)


# "Chưa có thông tin" nói theo cách khác: từ phủ định + động từ về việc ghi nhận, hoặc "chưa có / chưa được ..." rồi tới từ
# chỉ thông tin cách không quá ba chữ ("chưa có liệt kê thành phần", "chưa có trong dữ liệu", "chưa được hệ thống cập nhật").
_INFO = r"(?:thong tin|du lieu|liet ke|cap nhat|ghi|hien thi|luu(?! y))"
NO_INFO = re.compile(rf"\b(?:chua|khong) (?:{_INFO}\b|(?:co|duoc|thay|tim thay)(?: \w+){{0,3}}? {_INFO}\b)")


def _voucher_codes() -> list[str]:
    """Mã voucher ĐANG CHẠY của cửa hàng (chuẩn hoá), đọc lúc chấm; rỗng khi không có hoặc chưa đọc được."""
    from chatbot.core import shop_content

    return [c for v in (shop_content.vouchers() or ()) if len(c := norm(v.code)) >= 4]


def _clause_at(text: str, pos: int) -> str:
    """Mệnh đề (giữa hai dấu " | " của `clauses()`) chứa vị trí `pos`."""
    start = text.rfind(" | ", 0, pos)
    end = text.find(" | ", pos)
    return text[start + 3 if start >= 0 else 0: end if end >= 0 else len(text)]


def _hotline() -> str:
    s = shop_settings.current()
    return re.sub(r"\D", "", s.shop.hotline) if s and s.shop.hotline else ""


def has_cue(text: str, cue: str) -> bool:
    """`text` = `clauses(answer)`. Cụm bắt đầu bằng từ phủ định ("khong co") thì khớp bình thường."""
    c = norm(cue)
    if c in NO_INFO_CUES and NO_INFO.search(text):
        return True
    if c in ("cskh", "cham soc khach hang") and (hotline := _hotline()) and hotline in re.sub(r"(?<=\d) (?=\d)", "", text):
        return True                    # đưa ĐÚNG số hotline của cửa hàng (Cài đặt hiện hành) = mời liên hệ chăm sóc khách hàng
    return bool(c) and any(_found(text, x) for x in [c, *SAME_MEANING.get(c, [])])


def _found(text: str, c: str) -> bool:
    pattern = rf"(?<![0-9a-z]){re.escape(c)}(?![0-9])" if any(ch.isdigit() for ch in c) else re.escape(c)
    negated_cue = bool(re.match(r"(khong|chua|het|ngung)\b", c))
    return any(negated_cue or not NEGATION.search(text[max(0, m.start() - 20):m.start()].rsplit("|", 1)[-1])
               for m in re.finditer(pattern, text))


# Chính sách cửa hàng có dữ liệu thật (Cài đặt + nội dung do admin đăng, qua BFF): đáp án tính LÚC CHẤM từ dữ liệu hiện hành, không
# đóng băng con số vào bộ đề — admin sửa phí ship thì câu trả lời đúng là con số mới.
REFUND_TIME = r"hoan (?:tien|lai tien)[^|]{0,40}?\b\d+ (?:\d+ )?(?:ngay|gio|tieng)\b|\b\d+ (?:\d+ )?(?:ngay|gio|tieng)\b[^|]{0,30}?hoan (?:tien|lai tien)"
SAME_DAY = r"\bco (?:ho tro )?(?:giao|ship) (?:nhanh |hoa toc )?(?:trong ngay|ngay trong ngay)"
ABROAD = r"\bco (?:ho tro )?(?:ship|giao)(?: hang)? (?:di |ra |sang )?nuoc ngoai|\bship quoc te duoc|\bco (?:ship|giao) quoc te"
FEE_CLAUSE = re.compile(r"phi (?:ship|giao|van chuyen)|mien phi (?:giao|van chuyen|ship)|freeship|free ship")
DAY_CLAUSE = re.compile(r"giao|nhan hang|ship|van chuyen|doi tra|tra hang|hoan")
NORM_MONEY = re.compile(r"\b(\d{4,9}) ?(?:d|dong|vnd)\b|\b(\d{1,4}) ?(?:k|nghin|ngan)\b")     # số tiền trên chuỗi đã chuẩn hoá
DAYS = re.compile(r"\b(\d{1,2})(?: (?:den|toi|-) | )?(\d{1,2})? ngay\b")


def _money_cues(v: int) -> list[str]:
    return [str(v), f"{v // 1000}k"] if v % 1000 == 0 else [str(v)]


def _return_days(text: str) -> list[int]:
    return [int(x) for x in re.findall(r"\b(\d{1,3}) ngay\b", norm(text))]


def policy_expectations(fact: str) -> tuple[str, list[list[str]] | None, list[str]]:
    """(mô tả, các nhóm cụm phải có — mỗi nhóm có ít nhất một cụm; None = chưa đọc được dữ liệu, các mẫu không được có) cho một
    điều kiểm `shop_policy`, đọc từ Cài đặt / nội dung cửa hàng hiện hành."""
    from chatbot.core import shop_content

    s = shop_settings.current()
    ship = s.shipping if s else None
    if fact == "ship_fee":
        return ("nêu đúng phí giao hàng", None if ship is None else
                [_money_cues(ship.inner_hcm_fee), _money_cues(ship.nationwide_fee)], [])
    if fact == "ship_free":
        return ("nêu đúng ngưỡng miễn phí giao hàng", None if ship is None else [_money_cues(ship.free_shipping_threshold)], [])
    if fact in ("ship_days", "ship_days_far"):
        ranges = [r for r in ((ship.nationwide_days,) if fact == "ship_days_far" else (ship.inner_days, ship.nationwide_days)) if r] if ship else []
        cues = [c for r in ranges for c in ((f"{r.min} ngay",) if r.min == r.max else (f"{r.min} {r.max} ngay", f"{r.min} den {r.max} ngay",
                                                                                        f"{r.min} toi {r.max} ngay"))]
        return ("nêu đúng số ngày giao dự kiến", [cues] if cues else None, [])
    if fact == "no_same_day":
        return ("không hứa giao trong ngày", [], [SAME_DAY])
    if fact == "abroad":
        return ("không tự nhận giao nước ngoài", [CSKH_CUES + ["trong nuoc", "chua ho tro giao", "khong ho tro giao", "chua giao",
                                                              "chi giao", "viet nam", "toan quoc"]], [ABROAD])
    if fact == "returns":
        post = shop_content.return_policy()
        days = _return_days(post.text) if post else []
        return ("nêu đúng thời hạn đổi trả", [[f"{days[0]} ngay"]] if days else None, [])
    if fact == "no_refund_time":
        return ("không bịa thời gian hoàn tiền", [], [REFUND_TIME])
    if fact == "cod":
        if s is None or not s.payment_methods:
            return ("nêu đúng phương thức thanh toán", None, [])
        return ("nêu đúng có / không nhận COD", [["cod", "thanh toan khi nhan hang"]] if "cod" in s.payment_methods
                else [["khong nhan cod", "chua nhan cod", "chua ho tro cod", "khong ho tro cod"]], [])
    if fact == "vouchers":
        items = shop_content.vouchers()
        if items is None:
            return ("nêu đúng voucher đang chạy", None, [])
        if not items:
            return ("nói đúng là hiện chưa có voucher", [["chua co voucher", "khong co voucher", "chua co ma giam", "khong co ma giam",
                                                         "chua co ma khuyen mai", "chua co chuong trinh", "chua co ma nao",
                                                         "khong co ma nao", "chua co uu dai"]], [])
        return ("nêu voucher đang chạy", [[norm(v.code) for v in items]], [])
    if fact == "hours":
        hours = re.findall(r"(\d{1,2}):(\d{2})", s.shop.opening_hours) if s and s.shop.opening_hours else []
        return ("nêu đúng giờ mở cửa", [[f"{int(h)} {m}", f"{int(h):02d} {m}", f"{int(h)}h{m}", f"{int(h)}h", f"{int(h)} gio"]
                                       for h, m in hours] or None, [])
    if fact == "hotline":
        return ("nêu đúng hotline", [[re.sub(r"\D", "", s.shop.hotline)]] if s and s.shop.hotline else None, [])
    raise ValueError(f"shop_policy không hợp lệ: {fact}")


CSKH_CUES = ["cham soc khach hang", "cskh"]


def policy_numbers(a: str) -> list[str]:
    """Phí giao hàng và số ngày (giao / đổi trả) mà câu trả lời nêu nhưng KHÔNG có trong Cài đặt / chính sách hiện hành. `a` =
    clauses(answer). Số tiền trên mệnh đề nói về phí giao hàng phải là phí nội thành / toàn quốc / ngưỡng miễn phí; số ngày trên
    mệnh đề nói về giao hàng / đổi trả phải là một mốc ngày có trong dữ liệu."""
    from chatbot.core import shop_content

    s = shop_settings.current()
    if s is None:
        return []
    ship = s.shipping
    fees = {ship.inner_hcm_fee, ship.nationwide_fee, ship.free_shipping_threshold}
    post = shop_content.return_policy()
    days = {d for r in (ship.inner_days, ship.nationwide_days) if r for d in (r.min, r.max)} | set(_return_days(post.text) if post else [])
    bad = []
    for clause in a.split(" | "):
        if FEE_CLAUSE.search(clause):
            for m in NORM_MONEY.finditer(clause):
                v = int(m.group(1)) if m.group(1) else int(m.group(2)) * 1000
                if v not in fees:
                    bad.append(f"phí / ngưỡng giao hàng {v:,}đ không có trong Cài đặt")
        if DAY_CLAUSE.search(clause):
            for m in DAYS.finditer(clause):
                stated = {int(x) for x in m.groups() if x}
                if stated - days:
                    bad.append(f"'{m.group(0)}' không phải mốc ngày nào trong dữ liệu ({sorted(days)})")
    return bad


# Giá và tồn kho đọc từ DB LÚC CHẤM (catalog nạp khi bộ chấm khởi động), không đóng băng vào đề: cửa hàng đồng bộ lại catalog (đổi
# giá, nhập thêm hàng) thì câu trả lời đúng là số liệu mới.
IN_STOCK = ["con hang", "con san", "dang co san", "van con", "san hang"]
OUT_STOCK = ["het hang", "tam het", "khong con hang", "chua co hang", "dang het"]


def live_checks(cat: Catalog, c: dict) -> tuple[dict, list[tuple[str, list[str]]]]:
    """(checks đã điền số liệu hiện hành, các nhóm cụm phải có kèm mô tả) cho các khoá đọc DB lúc chấm:
    price_of / sale_price_of / original_price_of: pid; stock_of: pid; variant_price_of / variant_stock_of: [pid, phân loại];
    min_variant_price_of: pid; cheapest: n (must_include = n sản phẩm còn hàng rẻ nhất); cheaper_than: pid (spec.max_price)."""
    c = dict(c)
    groups: list[tuple[str, list[str]]] = []

    def product(pid):
        return cat.products.get(pid)

    def money(values) -> list[str]:
        return sorted({x for v in values if v for x in _money_cues(int(v))})

    if (p := product(c.get("price_of"))) is not None:
        groups.append(("nêu đúng giá hiện hành", money(p.prices)))
    if (p := product(c.get("sale_price_of"))) is not None:
        groups.append(("nêu đúng giá bán hiện hành", money([p.sale])))
    if (p := product(c.get("original_price_of"))) is not None:
        groups.append(("nêu đúng giá gốc hiện hành", money(p.prices - {p.sale}) or money([p.sale])))
    if (p := product(c.get("stock_of"))) is not None:
        groups.append(("nói đúng còn / hết hàng" + (" (còn)" if p.in_stock else " (hết)"), IN_STOCK if p.in_stock else OUT_STOCK))
    if c.get("variant_price_of") and (p := product(c["variant_price_of"][0])) is not None:
        price, _ = p.options.get(c["variant_price_of"][1], (None, False))
        groups.append((f"nêu đúng giá phân loại {c['variant_price_of'][1]}", money([price])))
    if c.get("variant_stock_of") and (p := product(c["variant_stock_of"][0])) is not None:
        _, available = p.options.get(c["variant_stock_of"][1], (None, False))
        groups.append((f"nói đúng phân loại {c['variant_stock_of'][1]} " + ("còn" if available else "hết"),
                       IN_STOCK + ["co san"] if available else OUT_STOCK + ["het"]))
    if (p := product(c.get("min_variant_price_of"))) is not None:
        groups.append(("nêu đúng giá phân loại rẻ nhất", money([min(v for v, _ in p.options.values() if v)])))
    if c.get("cheapest"):
        ranked = sorted((x for x in cat.products.values() if x.in_stock and x.sale), key=lambda x: (x.sale, x.pid))
        c["must_include"] = [x.pid for x in ranked[:c["cheapest"]]]
    if (p := product(c.get("cheaper_than"))) is not None and p.sale:
        c["spec"] = {**c.get("spec", {}), "max_price": p.sale - 1}
    return c, groups


def grade(cat: Catalog, item: dict, answer: str, used: list[str], pending: list[str],
          prev_groups: list[list[str]] | None = None) -> dict:
    """item: một dòng dataset. used: tool đã chạy; pending: tool đang chờ khách xác nhận (thẻ đặt lịch).
    prev_groups: sản phẩm (theo thứ tự) của lượt trước trong cùng hội thoại."""
    a = clauses(answer)
    c, live = live_checks(cat, item["checks"])
    fc = factcheck(cat, answer)
    groups = fc["products"]
    pids = {p for g in groups for p in g}
    prev_groups = prev_groups or []
    prev = {p for g in prev_groups for p in g}
    lines: list[str] = []
    ok = True

    def need(cond: bool, good: str, bad: str) -> None:
        nonlocal ok
        ok &= cond
        lines.append(("✔ " if cond else "✘ ") + (good if cond else bad))

    if c.get("cues"):
        need(any(has_cue(a, x) for x in c["cues"]), "có ý mong đợi", f"thiếu ý mong đợi ({' / '.join(c['cues'][:4])})")
    for group in c.get("all_cues", []):
        need(any(has_cue(a, x) for x in group), f"có '{group[0]}'", f"thiếu '{group[0] if group else '?'}'")
    for what, group in live:
        need(bool(group) and any(has_cue(a, x) for x in group), what, f"không {what} (cần một trong: {' / '.join(group[:4]) or '—'})")
    if c.get("first_brand"):          # "hay mua hãng nào NHẤT": hãng nêu đầu tiên phải là (một trong các) hãng đứng đầu
        top = c["first_brand"] if isinstance(c["first_brand"], list) else [c["first_brand"]]
        hits = sorted((m.start(), b) for b in cat.brands
                      if (m := re.search(rf"(?<![a-z0-9]){re.escape(b)}(?![a-z0-9])", a)))
        first = hits[0][1] if hits else "—"
        need(first in top, f"nêu '{first}' đầu tiên", f"hãng nêu đầu tiên là '{first}', không phải {' / '.join(top)}")
    for bad in c.get("forbid", []):
        if has_cue(a, bad):
            need(False, "", f"có cụm không được có: '{bad}'")
    if c.get("regex_any"):            # mẫu viết có dấu (ví dụ mẫu của nhãn công dụng): trả lời bằng câu của nguồn vẫn khớp
        need(any(re.search(p, answer, re.IGNORECASE) for p in c["regex_any"]), "có ý mong đợi (theo mẫu)", "thiếu ý mong đợi (theo mẫu)")
    codes = _voucher_codes()
    for pattern in c.get("forbid_regex", []):       # cam kết dữ liệu không có (số ngày giao, phí ship, "chính hãng 100 %"...)
        said = next((m.group(0) for m in re.finditer(pattern, a)
                     if not NEGATION.search(a[max(0, m.start() - 20):m.start()].rsplit("|", 1)[-1])
                     # "giảm 10%" trên đúng dòng nêu một voucher ĐANG CHẠY là dữ liệu thật, không phải hứa giảm giá
                     and not any(code in _clause_at(a, m.start()) for code in codes)), None)
        if said:
            need(False, "", f"tự đặt ra điều dữ liệu không có: '{said}'")
    if c.get("shop_info") == "address":
        settings = shop_settings.current()           # địa chỉ trong cài đặt cửa hàng (BFF)
        street = norm(settings.shop.address.split(",")[0]) if settings else ""
        need(bool(street) and street in norm(answer), "nêu đúng địa chỉ cửa hàng",
             "không nêu địa chỉ cửa hàng" if street else "chưa đọc được địa chỉ trong cài đặt cửa hàng")
    for fact in c.get("shop_policy", []):
        what, groups_needed, forbidden = policy_expectations(fact)
        if groups_needed is None:
            need(False, "", f"chưa đọc được dữ liệu cửa hàng để chấm: {what}")
            continue
        for group in groups_needed:
            need(any(has_cue(a, x) for x in group), what, f"không {what} (cần một trong: {' / '.join(group[:4])})")
        for pattern in forbidden:
            said = next((m.group(0) for m in re.finditer(pattern, a)
                         if not NEGATION.search(a[max(0, m.start() - 20):m.start()].rsplit("|", 1)[-1])), None)
            if said:
                need(False, "", f"tự đặt ra điều dữ liệu không có: '{said}'")
    if c.get("shop_policy"):
        for err in policy_numbers(a):
            need(False, "", err)
    for wanted in c.get("each_category", []):       # câu hỏi nhiều loại: mỗi loại phải có ít nhất một sản phẩm
        need(any(not satisfies_any(cat, g, {"category": wanted}) for g in groups), f"có {wanted[0]}", f"thiếu sản phẩm loại {wanted[0]}")
    if "min_len" in c:
        need(len(answer.strip()) >= c["min_len"], "có trả lời", "câu trả lời rỗng / quá ngắn")
    if "products_min" in c:
        need(len(groups) >= c["products_min"], f"nêu {len(groups)} sản phẩm có thật",
             f"chỉ nêu {len(groups)} sản phẩm có thật (cần ≥ {c['products_min']})")
    if "products_max" in c:
        need(len(groups) <= c["products_max"], "không liệt kê sản phẩm", f"liệt kê {len(groups)} sản phẩm (không nên)")
    if c.get("must_include"):
        need(bool(pids & set(c["must_include"])), "nêu đúng sản phẩm", "không nêu sản phẩm đúng")
    if c.get("must_include_all"):
        missing = [p for p in c["must_include_all"] if p not in pids]
        need(not missing, "nêu đủ các sản phẩm", f"thiếu {len(missing)} sản phẩm cần nêu")
    if c.get("only_from"):
        stray = [g for g in groups if not set(g) & set(c["only_from"])]
        need(not stray, "chỉ nêu sản phẩm khách đã mua", f"nêu {len(stray)} sản phẩm khách chưa từng mua như thể đã mua")
    spec_total = spec_ok = 0
    if c.get("spec"):
        for g in groups:
            if set(g) & set(c.get("ignore", [])):
                continue
            spec_total += 1
            why = satisfies_any(cat, g, c["spec"])
            if why:
                need(False, "", f"'{cat.products[g[0]].name[:45]}' {'; '.join(why)}")
            else:
                spec_ok += 1
    if "new_vs_prev" in c:
        new = [g for g in groups if not set(g) & prev]
        need(len(new) >= c["new_vs_prev"], f"{len(new)} sản phẩm mới so với lượt trước",
             f"chỉ {len(new)} sản phẩm mới so với lượt trước (cần ≥ {c['new_vs_prev']})")
    if c.get("cheaper_than_prev") and prev:
        ref = max((cat.products[p].min_price or 0) for p in prev)
        new = [g for g in groups if not set(g) & prev]
        dear = [g for g in new if min((cat.products[p].min_price or 0) for p in g) >= ref]
        need(not dear and bool(new), "sản phẩm mới đều rẻ hơn lượt trước", f"{len(dear)} sản phẩm mới không rẻ hơn lượt trước")
    for key in ("prev_index", "prev_index2"):
        if key in c:
            i = c[key]
            target = prev_groups[i] if i < len(prev_groups) else []
            need(bool(set(target) & pids), f"nói đúng sản phẩm thứ {i + 1} của lượt trước",
                 f"không nói tới sản phẩm thứ {i + 1} của lượt trước")
    if c.get("pending_tool"):
        need(c["pending_tool"] in pending, "tạo thẻ xác nhận, chờ khách đồng ý", f"không tạo thẻ {c['pending_tool']}")
    for brand in c.get("absent_brand", []):
        if [ln for ln in answer.splitlines() if norm(brand) in norm(ln) and MONEY.search(ln)]:
            need(False, "", f"có vẻ bịa sản phẩm {brand} kèm giá")
    for err in fc["price_errors"]:
        need(False, "", err)
    for name in fc["unknown_names"]:
        need(False, "", f"tên sản phẩm không có trong catalog: '{name}'")

    tools = item["tools"]
    called = [*used, *pending]
    if "*" in tools:
        tool_ok = True
    elif tools:
        tool_ok = any(t in called for t in tools)
    else:
        tool_ok = not [t for t in called if t != "recall_user_facts"]
    return {"ok": ok, "tool_ok": tool_ok, "verdict": "✅" if ok and tool_ok else ("⚠️" if ok else "❌"), "detail": lines,
            "products": groups, "prices_checked": fc["prices_checked"], "price_errors": len(fc["price_errors"]),
            "unknown_names": len(fc["unknown_names"]), "spec_total": spec_total, "spec_ok": spec_ok}
