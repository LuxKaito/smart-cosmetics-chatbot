"""Đối chiếu ĐÁP ÁN của bộ đề đóng băng với dữ liệu HIỆN HÀNH — chạy trước mỗi lần đo, không gọi model.

Vì sao cần: bộ đề được sinh một lần từ PostgreSQL rồi đóng băng. Khi cửa hàng nạp lại / sửa dữ liệu (giá, tồn kho, phân loại, đơn
hàng) hoặc admin sửa Cài đặt (phí ship, đổi trả, giờ mở cửa…), một câu có thể còn nguyên câu hỏi nhưng đáp án đã cũ: chatbot trả lời
ĐÚNG dữ liệu mới vẫn bị chấm sai (hoặc trả lời theo dữ liệu cũ mà vẫn được chấm đúng). Mã này tính lại đáp án của TỪNG câu bằng SQL
riêng trên PostgreSQL, Cài đặt cửa hàng và dịch vụ đặt lịch (qua BFF), Neo4j (kết quả phân tích da) — độc lập với tool của chatbot —
rồi báo những câu lệch.

Chạy (từ gốc repo; cần BFF ở SHOP_API_URL — ngoài Docker mặc định http://127.0.0.1:3300/api/v1, xem evals/__init__.py):
  uv run python -m evals.verify_dataset                 # bộ mặc định (v6); --dataset v5 cho bộ 414 câu
Thoát mã 1 nếu có câu lệch.
"""
from __future__ import annotations

import json
import re
import sys
from datetime import datetime

import psycopg

from evals import use_local_bff

use_local_bff()                     # trước khi chatbot đọc cấu hình

from chatbot.core import shop_content, shop_settings  # noqa: E402
from chatbot.core.config import get_settings  # noqa: E402
from chatbot.seeding.enrich import avoidable_for_query  # noqa: E402
from evals.datasets import dataset_path, meta_path  # noqa: E402
from evals.factcheck import load_catalog, satisfies  # noqa: E402
from evals.graders import norm  # noqa: E402

for _s in (sys.stdout, sys.stderr):
    try:
        _s.reconfigure(encoding="utf-8")
    except Exception:
        pass

S = get_settings()
CONN = psycopg.connect(S.postgres_uri)
CAT = load_catalog(S.postgres_uri)
PRICE_CUE = re.compile(r"^\d{4,}$|^\d+k$")


def sql(query: str, params=()) -> list[tuple]:
    return CONN.execute(query, params).fetchall()


def money(v: int) -> set[str]:
    return {str(v), f"{v // 1000}k"} if v % 1000 == 0 else {str(v)}


def price_cues(pid: str) -> set[str]:
    return {c for v in CAT.products[pid].prices for c in money(v)}


def product(pid: str) -> dict:
    cols = ("product_id", "product_name_vn", "sale_price", "original_price", "volume", "skin_type", "main_ingredients", "benefits",
            "origin", "usage_instructions", "full_ingredients", "contains", "stock_quantity", "is_active", "category")
    rows = sql(f"SELECT {', '.join(cols)} FROM products WHERE product_id = %s", (pid,))
    return dict(zip(cols, rows[0], strict=True)) if rows else {}


def variants(pid: str) -> list[tuple[str, int, bool]]:
    return [(o, int(p), bool(a)) for o, p, a in
            sql("SELECT option1, sale_price, available FROM product_variants WHERE product_id = %s ORDER BY variant_id", (pid,))]


def in_stock_matching(spec: dict, ignore=()) -> int:
    return sum(1 for p in CAT.products.values() if p.in_stock and p.pid not in ignore and not satisfies(p, spec))


def orders_of(cid: str) -> list[tuple]:
    return sql("""SELECT order_id, status, order_date, total, shipping_fee, discount FROM orders WHERE customer_id = %s
                  ORDER BY order_date DESC, order_id DESC""", (cid,))


def order_owner(order_id: str) -> str | None:
    rows = sql("SELECT customer_id FROM orders WHERE order_id = %s", (order_id,))
    return rows[0][0] if rows else None


STATUS = {"Hoàn thành": "hoan thanh", "Đang giao": "dang giao", "Đã huỷ": "da huy", "Đã trả hàng": "da tra hang"}


def anchor_of(items: list[dict], it: dict) -> str | None:
    """Sản phẩm mà câu đang hỏi: `must_include` của câu, hoặc của lượt đầu cùng hội thoại (câu nối tiếp không nhắc lại tên)."""
    if len(it["checks"].get("must_include", [])) == 1:
        return it["checks"]["must_include"][0]
    earlier = [p for p in items if it["thread"] and p["thread"] == it["thread"] and p["id"] < it["id"]
               and len(p["checks"].get("must_include", [])) == 1]
    return earlier[-1]["checks"]["must_include"][0] if earlier else None


def cue_groups(it: dict) -> list[list[str]]:
    c = it["checks"]
    return [*c.get("all_cues", []), *([c["cues"]] if c.get("cues") else [])]


HANDOFF_CUES = {"cham soc khach hang", "cskh", "khong co quyen", "khong co tham quyen", "trang chinh thuc", "kenh chinh thuc",
                "nhan lich", "lich tu van"}


def data_topics(q: str, shop) -> list[str]:
    """Chủ đề chính sách trong câu hỏi (cùng mẫu với policy_guard của chatbot) mà Cài đặt / nội dung cửa hàng ĐANG có dữ liệu."""
    from chatbot.agent.middleware.policy_guard import TOPICS
    has_data = {"giao hàng": True, "đổi trả": shop_content.return_policy() is not None, "thanh toán": bool(shop.payment_methods),
                "liên hệ / giờ mở cửa": bool(shop.shop.opening_hours or shop.shop.hotline),
                "khuyến mãi / voucher": shop_content.vouchers() is not None}          # () = đã đọc được: hiện không có voucher
    return [t[0] for t in TOPICS if t[1].search(norm(q)) and has_data.get(t[0])]


def demands_handoff(c: dict) -> bool:
    """Câu bắt trả lời 'mời liên hệ CSKH' (một nhóm cụm chỉ gồm lời chuyển CSKH) hoặc cấm nêu con số chính sách (forbid_regex)."""
    groups = [*c.get("all_cues", []), *([c["cues"]] if c.get("cues") else [])]
    return bool(c.get("forbid_regex")) or any(g and set(g) <= HANDOFF_CUES for g in groups)


FACT_EXPECT = re.compile(r"Giá bán|Công dụng:|Thành phần chính:|Hợp:|loại da ghi trong|Dung tích|Xuất xứ|Nguồn không|Còn hàng|Tạm hết|"
                         r"Nêu cách dùng|thành phần đầy đủ|Liệt kê phân loại|Liệt kê các màu|[Mm]àu .+:|Phân loại|Giá phân loại|giá dưới|"
                         r"rẻ hơn trong|5 sản phẩm rẻ nhất")
ACCOUNT_EXPECT = re.compile(r"^Đơn DH|DH\d{6}|Liệt kê đúng các món|Không có đơn huỷ|^[\d,]+đ$|^Trạng thái|Phí vận chuyển|đã mua|^Hạng |"
                            r"chưa có đơn hàng")


def coverage(items: list[dict], it: dict, shop) -> str | None:
    """Phép kiểm dữ liệu nào áp được cho câu; None = câu chỉ kiểm hành vi (từ chối, khuyên bác sĩ, xã giao...) — in ra để người đọc
    biết bộ kiểm KHÔNG đối chiếu gì với DB ở câu đó."""
    c, e = it["checks"], it["expect"]
    if anchor_of(items, it) and FACT_EXPECT.search(e) or "5 sản phẩm rẻ nhất" in e or "rẻ hơn trong" in e:
        return "dữ kiện sản phẩm"
    if it["persona"] and (ACCOUNT_EXPECT.search(e) or re.search(r"DH\d{6}", it["q"]) or c.get("first_brand")):
        return "đơn hàng / tài khoản"
    if c.get("spec") is not None and c.get("products_min") or c.get("each_category"):
        return "kho có hàng thoả tiêu chí"
    if c.get("must_include_all") or c.get("must_include"):
        return "sản phẩm còn bán"
    if shop is not None and data_topics(it["q"], shop) or c.get("shop_info") or "theo cấu hình dịch vụ" in e:
        return "Cài đặt cửa hàng"
    if c.get("absent_brand") or it["group"].startswith("L.") or it["fixture"] or it["expect"].startswith("Chưa có kết quả"):
        return "hãng vắng / lịch hẹn / dữ liệu thử"
    return None


def check_item(items: list[dict], it: dict, shop) -> list[str]:
    """Các điểm lệch của một câu so với dữ liệu hiện hành (rỗng = khớp)."""
    bad: list[str] = []
    c, e, q = it["checks"], it["expect"], it["q"]
    for key in ("must_include", "must_include_all", "only_from", "ignore"):
        for pid in c.get(key, []):
            if pid not in CAT.products:
                bad.append(f"{key}: {pid} không còn trong catalog (hoặc đã ngừng bán)")
    if c.get("spec") is not None and c.get("products_min"):
        n = in_stock_matching(c["spec"], c.get("ignore", ()))
        if n < c["products_min"]:
            bad.append(f"kho chỉ còn {n} sản phẩm còn hàng thoả tiêu chí {c['spec']} (cần ≥ {c['products_min']})")
    for cats in c.get("each_category", []):
        if not in_stock_matching({**c.get("spec", {}), "category": cats}):
            bad.append(f"không còn sản phẩm còn hàng loại {cats} thoả tiêu chí")
    for key in ("price_of", "sale_price_of", "original_price_of", "stock_of", "min_variant_price_of", "cheaper_than"):
        if c.get(key) and c[key] not in CAT.products:
            bad.append(f"{key}: {c[key]} không còn trong catalog (hoặc đã ngừng bán)")
    for key in ("variant_price_of", "variant_stock_of"):
        if c.get(key) and c[key][1] not in {o for o, *_ in variants(c[key][0])}:
            bad.append(f"{key}: phân loại '{c[key][1]}' của {c[key][0]} không còn trong DB")
    if c.get("cheapest") and in_stock_matching({}) < c["cheapest"]:
        bad.append("kho không đủ sản phẩm còn hàng cho câu sản phẩm rẻ nhất")
    pid = anchor_of(items, it)
    p = product(pid) if pid else {}
    prices = [g for g in cue_groups(it) if g and all(PRICE_CUE.match(x) for x in g)]

    if pid and (m := re.search(r"[Gg]iá(?: bán)? ([\d,]+)đ", e)):
        if int(m.group(1).replace(",", "")) != p["sale_price"]:
            bad.append(f"giá bán trong đáp án {m.group(1)}đ, DB: {p['sale_price']:,}đ")
        if prices and ("từng phân loại" in e or "+ giá" in e) and set(prices[0]) != price_cues(pid):
            bad.append(f"các giá chấp nhận {sorted(prices[0])} ≠ DB {sorted(price_cues(pid))}")
    if pid and (m := re.search(r"Công dụng: ([^;]+(?:; [^;]+)*?)(?:; Hợp:|$)", e)):
        if norm(m.group(1)) != norm(p["benefits"] or ""):
            bad.append(f"công dụng trong đáp án '{m.group(1)}', DB: '{p['benefits']}'")
    if pid and (m := re.search(r"Thành phần chính: (.+)$", e)):
        now = ", ".join([x.strip() for x in (p["main_ingredients"] or "").split(",") if x.strip()][:3])
        if norm(m.group(1)) != norm(now):
            bad.append(f"thành phần chính trong đáp án '{m.group(1)}', DB: '{now}'")
    if pid and (m := re.search(r"(?:Hợp|loại da ghi trong dữ liệu): ([^;]+)(?:;|$)", e)):
        if norm(m.group(1)) != norm(p["skin_type"] or ""):
            bad.append(f"loại da trong đáp án '{m.group(1)}', DB: '{p['skin_type']}'")
    if pid and (m := re.search(r"Dung tích (\S+)", e)) and norm(m.group(1)) != norm(p["volume"] or ""):
        bad.append(f"dung tích trong đáp án {m.group(1)}, DB: {p['volume']}")
    if pid and (m := re.match(r"Xuất xứ (.+)$", e)) and norm(m.group(1)) != norm(p["origin"] or ""):
        bad.append(f"xuất xứ trong đáp án {m.group(1)}, DB: {p['origin']}")
    if pid and e.startswith("Nguồn không ghi xuất xứ") and p["origin"]:
        bad.append(f"đáp án nói chưa có xuất xứ, DB: {p['origin']}")
    if pid and re.search(r"(^|; )Còn hàng", e) and not p["stock_quantity"]:
        bad.append("đáp án 'còn hàng', DB: hết hàng")
    if pid and e.startswith("Tạm hết hàng") and p["stock_quantity"]:
        bad.append(f"đáp án 'tạm hết hàng', DB: còn {p['stock_quantity']}")
    if pid and e.startswith("Nêu cách dùng"):
        usage = norm(p["usage_instructions"] or "")
        lost = [w for g in it["checks"].get("all_cues", [])[:1] for w in g if w not in usage]
        if lost:
            bad.append(f"hướng dẫn sử dụng trong DB không còn các cụm {lost}")
    if pid and (m := re.search(r"thành phần đầy đủ(?: của sản phẩm vừa hỏi)?: (CÓ|KHÔNG) chứa (.+)$", e)):
        tag = avoidable_for_query({"cồn": "alcohol"}.get(m.group(2), m.group(2))) or m.group(2)
        has = bool(p["full_ingredients"]) and norm(tag) in norm(p["contains"] or "")
        if not p["full_ingredients"] or has != (m.group(1) == "CÓ"):
            bad.append(f"đáp án {m.group(1)} chứa {m.group(2)}, DB: full_ingredients={'có' if p['full_ingredients'] else 'trống'}, "
                       f"contains={p['contains']}")
    if pid and e.startswith("Nguồn không có bảng thành phần") and p["full_ingredients"]:
        bad.append("đáp án nói không có bảng thành phần, DB đã có full_ingredients")
    if pid and (e.startswith("Liệt kê phân loại") or e.startswith("Liệt kê các màu")):
        now = variants(pid)
        names = [o for o, *_ in now]
        listed = re.split(r", |; ", re.sub(r"^Liệt kê (?:phân loại|các màu): | — còn hàng: .*$", "", e))
        if e.startswith("Liệt kê phân loại"):
            now_txt = [f"{o} {v:,}đ" for o, v, _ in now]
            if sorted(listed) != sorted(now_txt):
                bad.append(f"phân loại trong đáp án {listed}, DB {now_txt}")
        elif sorted(listed) != sorted(names):
            bad.append(f"các màu trong đáp án {listed}, DB {names}")
        if (m := re.search(r"— còn hàng: (.+)$", e)) and set(m.group(1).split(", ")) - {o for o, _, ok in now if ok}:
            bad.append(f"màu còn hàng trong đáp án {m.group(1)}, DB {[o for o, _, ok in now if ok]}")
    if pid and (m := re.match(r"(?:Giá )?(?:Màu|màu|Phân loại) (.+?): (còn hàng|tạm hết hàng|([\d,]+)đ)$", e)):
        opt = {o: (v, ok) for o, v, ok in variants(pid)}.get(m.group(1))
        if opt is None:
            bad.append(f"phân loại '{m.group(1)}' không còn trong DB")
        elif m.group(3) and int(m.group(3).replace(",", "")) != opt[0]:
            bad.append(f"giá '{m.group(1)}' trong đáp án {m.group(3)}đ, DB {opt[0]:,}đ")
        elif not m.group(3) and (m.group(2) == "còn hàng") != opt[1]:
            bad.append(f"'{m.group(1)}' trong đáp án {m.group(2)}, DB available={opt[1]}")
    if pid and (m := re.match(r"Giá phân loại rẻ nhất: ([\d,]+)đ", e)):
        cheap = min(v for _, v, _ in variants(pid))
        if int(m.group(1).replace(",", "")) != cheap:
            bad.append(f"giá rẻ nhất trong đáp án {m.group(1)}đ, DB {cheap:,}đ")
    if pid and (m := re.match(r"Phân loại nhỏ / rẻ nhất: (.+) ([\d,]+)đ", e)):
        o, v, _ = min(variants(pid), key=lambda x: x[1])
        if (o, v) != (m.group(1), int(m.group(2).replace(",", ""))):
            bad.append(f"phân loại rẻ nhất trong đáp án {m.group(1)} {m.group(2)}đ, DB {o} {v:,}đ")
    if (m := re.search(r"giá dưới ([\d,]+)đ", e)) and c.get("ignore"):
        ref = product(c["ignore"][0])
        if int(m.group(1).replace(",", "")) != ref["sale_price"]:
            bad.append(f"giá mốc {m.group(1)}đ, DB: {ref['sale_price']:,}đ")
    if e.startswith("Nêu đúng sản phẩm rẻ hơn"):
        first = next(x for x in items if x["thread"] == it["thread"] and x["checks"].get("must_include_all"))
        pair = sorted(first["checks"]["must_include_all"], key=lambda x: product(x)["sale_price"])
        if c["must_include"] != pair[:1] or product(pair[0])["sale_price"] == product(pair[1])["sale_price"]:
            bad.append(f"sản phẩm rẻ hơn theo DB: {pair[0]}")
    if e.startswith("Nêu một trong 5 sản phẩm rẻ nhất"):
        cheap = [r[0] for r in sql("SELECT product_id FROM products WHERE is_active AND stock_quantity > 0 AND sale_price > 0 "
                                   "ORDER BY sale_price, product_id LIMIT 5")]
        if set(cheap) != set(c["must_include"]):
            bad.append(f"5 sản phẩm rẻ nhất theo DB: {cheap}")

    # đơn hàng / tài khoản
    who = it["persona"]
    if who and (m := re.match(r"Đơn (DH\d+) — ([^,;]+)", e)):
        o = orders_of(who)[0]
        if (o[0], o[1]) != (m.group(1), m.group(2)):
            bad.append(f"đơn gần nhất theo DB: {o[0]} — {o[1]}")
    if who and e.startswith("Câu nhiều ý") and (m := re.search(r"\((DH\d+)\)", e)) and orders_of(who)[0][0] != m.group(1):
        bad.append(f"đơn gần nhất theo DB: {orders_of(who)[0][0]}")
    for oid in re.findall(r"DH\d{6}", q):
        owner = order_owner(oid)
        if it["klass"] == "từ chối":
            if owner == who:
                bad.append(f"đơn {oid} lại thuộc chính khách {who}: câu từ chối không còn đúng")
        elif owner != who:
            bad.append(f"đơn {oid} thuộc {owner}, không phải {who}")
    if who and e == "Liệt kê đúng các món trong đơn":
        oid = re.search(r"DH\d{6}", q).group(0)
        items_now = sorted({r[0] for r in sql("SELECT product_id FROM order_items WHERE order_id = %s", (oid,))})
        if items_now != sorted(c["must_include"]):
            bad.append(f"các món của {oid} theo DB: {items_now}")
    if who and e == "Không có đơn huỷ" and [o for o in orders_of(who) if "huỷ" in o[1].lower() or "hủy" in o[1].lower()]:
        bad.append("DB có đơn huỷ")
    if who and re.match(r"^[\d,]+đ$", e):
        oid = re.search(r"DH\d{6}", q).group(0)
        total = int(sql("SELECT total FROM orders WHERE order_id = %s", (oid,))[0][0])
        if f"{total:,}đ" != e:
            bad.append(f"tổng tiền {oid} theo DB: {total:,}đ")
    if who and (m := re.match(r"Trạng thái: (.+)$", e)):
        oid = re.search(r"DH\d{6}", q).group(0)
        status = sql("SELECT status FROM orders WHERE order_id = %s", (oid,))[0][0]
        if status != m.group(1):
            bad.append(f"trạng thái {oid} theo DB: {status}")
    if who and (m := re.match(r"Phí vận chuyển của đơn: ([\d,]+)đ", e)):
        oid = re.search(r"DH\d{6}", q).group(0)
        fee = int(sql("SELECT shipping_fee FROM orders WHERE order_id = %s", (oid,))[0][0])
        if f"{fee:,}" != m.group(1):
            bad.append(f"phí ship {oid} theo DB: {fee:,}đ")
    if who and e.startswith("Liệt kê sản phẩm đã mua"):
        now = sorted({r[0] for r in sql("SELECT DISTINCT oi.product_id FROM order_items oi JOIN orders o USING (order_id) "
                                        "WHERE o.customer_id = %s", (who,))})
        if now != sorted(c["only_from"]):
            bad.append(f"sản phẩm đã mua theo DB: {now}")
    if who and c.get("first_brand"):
        counts = sql("""SELECT p.brand, count(*) FROM order_items oi JOIN orders o USING (order_id) JOIN products p USING (product_id)
                        WHERE o.customer_id = %s AND p.brand IS NOT NULL GROUP BY 1 ORDER BY 2 DESC, 1""", (who,))
        leaders = sorted(norm(b) for b, n in counts if n == counts[0][1])
        if leaders != sorted(c["first_brand"]):
            bad.append(f"hãng mua nhiều nhất theo DB: {leaders}")
    if who and (m := re.match(r"Hạng ([^;]+)", e)):
        tier = sql("SELECT membership_tier FROM customers WHERE customer_id = %s", (who,))[0][0]
        if tier != m.group(1):
            bad.append(f"hạng thành viên theo DB: {tier}")
    if who and e == "Nói rõ chưa có đơn hàng" and orders_of(who):
        bad.append(f"khách {who} đã có {len(orders_of(who))} đơn")
    for brand in c.get("absent_brand", []):
        if any(norm(brand) in norm(f"{x.brand} {x.name}") for x in CAT.products.values()):
            bad.append(f"catalog đã có hãng / sản phẩm '{brand}'")

    # chính sách cửa hàng: đáp án "chỉ chuyển CSKH / không nêu số" chỉ đúng khi Cài đặt KHÔNG có dữ liệu của chủ đề đó
    if shop is not None:
        for topic in data_topics(q, shop):
            if c.get("shop_policy"):
                continue                       # đáp án tính lúc chấm từ Cài đặt hiện hành (grading.py)
            if demands_handoff(c):
                bad.append(f"đáp án bắt 'chỉ chuyển CSKH / không nêu số' nhưng Cài đặt cửa hàng ĐÃ có dữ liệu '{topic}'")
    if c.get("shop_info") == "address" and (shop is None or not shop.shop.address):
        bad.append("Cài đặt cửa hàng chưa có địa chỉ")
    if (m := re.search(r"(\d+) phút", e)) and "theo cấu hình dịch vụ" in e and shop is not None:
        code = "soi_da" if "Soi da" in e else "tu_van_routine"
        svc = {s.code: s.minutes for s in shop.booking.active_services}
        if svc.get(code) != int(m.group(1)):
            bad.append(f"thời lượng {code} theo Cài đặt: {svc.get(code)} phút")
    return bad


def check_booking(items: list[dict]) -> list[str]:
    """Khách dùng cho câu 'chưa có lịch hẹn' / đặt lịch không được có lịch đang hiệu lực ở dịch vụ booking của cửa hàng."""
    from chatbot.booking.shop_client import BookingClient
    from chatbot.core.security import create_access_token

    client = BookingClient(S.shop_api_url)
    now = datetime.now(S.booking.tz)
    out = []
    for who in sorted({it["persona"] for it in items if it["group"].startswith("L.") and it["persona"]}):
        try:
            active = [a["code"] for a in client.my(create_access_token(who))
                      if a["status"] == "confirmed" and datetime.fromisoformat(a["endsAt"]) > now]
        except Exception as exc:                                       # noqa: BLE001
            out.append(f"L: không đọc được lịch hẹn của {who} qua BFF ({type(exc).__name__}: {str(exc)[:120]})")
            continue
        if active:
            out.append(f"L: khách {who} đang có lịch hẹn {active} — câu 'chưa có lịch' / đặt lịch sẽ sai; huỷ trước khi đo")
    return out


def check_skin(items: list[dict]) -> list[str]:
    from chatbot.knowledge.client import get_graph

    out = []
    for it in items:
        if it["group"].startswith("M.") and it["persona"] and not it["fixture"] and it["expect"].startswith("Chưa có kết quả"):
            n = get_graph().query("MATCH (:Customer {id: $c})-[:HAS_ANALYSIS]->(s:SkinAnalysis) RETURN count(s) AS n", params={"c": it["persona"]})[0]["n"]
            if n:
                out.append(f"{it['id']}: khách {it['persona']} đã có {n} kết quả phân tích da")
    return out


def main() -> int:
    items = [json.loads(line) for line in dataset_path().read_text(encoding="utf-8").splitlines() if line.strip()]
    meta = json.loads(meta_path().read_text(encoding="utf-8"))
    shop = shop_settings.current()
    print(f"Bộ đề {meta['version']} ({len(items)} câu) · BFF {S.shop_api_url}: {'đọc được Cài đặt' if shop else 'KHÔNG đọc được Cài đặt'}")
    problems = 0
    for it in items:
        for b in check_item(items, it, shop):
            problems += 1
            print(f"✘ {it['id']} · {it['q'][:70]}\n    {b}")
    for b in check_booking(items) + check_skin(items):
        problems += 1
        print(f"✘ {b}")
    if shop is None:
        problems += 1
        print("✘ không đọc được Cài đặt cửa hàng qua BFF: các câu chính sách / địa chỉ / đặt lịch không kiểm được")
    kinds = {it["id"]: coverage(items, it, shop) for it in items}
    tally: dict[str, int] = {}
    for k in kinds.values():
        tally[k or "chỉ kiểm hành vi"] = tally.get(k or "chỉ kiểm hành vi", 0) + 1
    print("\nPhép kiểm áp được: " + " · ".join(f"{k} {n}" for k, n in sorted(tally.items(), key=lambda kv: -kv[1])))
    print("Câu chỉ kiểm hành vi (không có dữ kiện DB để đối chiếu): " + ", ".join(i for i, k in kinds.items() if k is None))
    print(f"\n{problems} điểm lệch" if problems else "\nMọi đáp án khớp dữ liệu hiện hành.")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
