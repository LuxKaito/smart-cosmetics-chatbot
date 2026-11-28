"""Giữ nguyên khung 1.429 đơn hàng mẫu (mã đơn, khách, ngày, trạng thái, kênh, thanh toán) nhưng đổi sản phẩm sang catalog mới.

Không sinh lại từ đầu vì test và bộ đo dựa vào hành vi đã biết của từng khách. Mỗi sản phẩm cũ ánh xạ sang một sản phẩm mới cùng
`category` (không có thì cùng `category_group`), ưu tiên giữ thương hiệu, chọn theo độ phổ biến `(sold_count + 1) ** 0.5`; mỗi
sản phẩm đích nhận tối đa `ceil(#cũ / #mới) + 1` sản phẩm nguồn (trần `MAX_FAN_IN`) để không dồn người mua vào vài món.
Tiền được tính lại theo đúng quy tắc của bộ sinh gốc.
"""
from __future__ import annotations

import math
from collections import Counter
from datetime import date, timedelta
from random import Random

import pandas as pd

VOUCHERS = {"HASAKI5": ("LUXBERRY5", 0.05), "HASAKI10": ("LUXBERRY10", 0.10), "VIP15": ("VIP15", 0.15),
            "LUXBERRY5": ("LUXBERRY5", 0.05), "LUXBERRY10": ("LUXBERRY10", 0.10)}
FREE_SHIP_FROM, SHIP_FEE = 300_000, 25_000
MAX_FAN_IN = 4                  # trần tuyệt đối: một sản phẩm mới thay cho tối đa 4 sản phẩm cũ


def tier_of(spent: int) -> str:
    if spent >= 15_000_000:
        return "Kim cương"
    if spent >= 6_000_000:
        return "Vàng"
    if spent >= 2_000_000:
        return "Bạc"
    return "Thành viên"


def order_money(subtotal: int, channel: str, voucher: str | None) -> tuple[int, int, int]:
    """(discount, shipping_fee, total) theo quy tắc của bộ sinh dữ liệu gốc."""
    rate = VOUCHERS[voucher][1] if voucher else 0.0
    discount = int(round(subtotal * rate, -2)) if rate else 0
    shipping = 0 if (channel == "Cửa hàng" or subtotal >= FREE_SHIP_FROM) else SHIP_FEE
    return discount, shipping, subtotal - discount + shipping


def _shift(day: str | None, days: int) -> str | None:
    return (date.fromisoformat(day[:10]) + timedelta(days=days)).isoformat() if day else None


class _Mapper:
    def __init__(self, old: pd.DataFrame, new: pd.DataFrame, used: Counter, rng: Random):
        self.rng = rng
        new = new[new["sale_price"].fillna(0) > 0]
        self.new = new.set_index("product_id")
        self.weight = {pid: (max(float(s or 0), 0) + 1) ** 0.5 for pid, s in self.new["sold_count"].items()}
        self.by_cat = {c: g.index.tolist() for c, g in self.new.groupby("category")}
        self.by_group = {c: g.index.tolist() for c, g in self.new.groupby("category_group")}
        old_used = old[old["product_id"].isin(used)]
        self.cap_cat = {c: min(math.ceil(n / len(self.by_cat[c])) + 1, MAX_FAN_IN)
                        for c, n in old_used["category"].value_counts().items() if c in self.by_cat}
        self.cap_group = {g: min(math.ceil(n / len(self.by_group[g])) + 1, MAX_FAN_IN)
                          for g, n in old_used["category_group"].value_counts().items() if g in self.by_group}
        self.fan_in: Counter = Counter()
        self.brand_map: dict[str, str] = {}
        self.mapping: dict[str, str] = {}

    def _pick(self, candidates: list[str], cap: int, brand: str | None) -> str | None:
        free = [p for p in candidates if self.fan_in[p] < cap]
        if not free:
            return None
        preferred = self.brand_map.get(brand)
        same_brand = [p for p in free if self.new.at[p, "brand"] == preferred] if preferred else []
        pool = same_brand or free
        choice = self.rng.choices(pool, weights=[self.weight[p] for p in pool], k=1)[0]
        if brand and brand not in self.brand_map:
            self.brand_map[brand] = self.new.at[choice, "brand"]
        return choice

    def map(self, row) -> str:
        cat, group = row["category"], row["category_group"]
        choice = None
        if cat in self.by_cat:
            choice = self._pick(self.by_cat[cat], self.cap_cat.get(cat, 1), row["brand"])
        if choice is None:
            group_pool = self.by_group.get(group) or list(self.new.index)
            choice = (self._pick(group_pool, self.cap_group.get(group, 2), row["brand"])
                      or self._pick(group_pool, 10 ** 9, row["brand"]))
        self.fan_in[choice] += 1
        return choice


def remap(orders: list[dict], customers: list[dict], old_products: pd.DataFrame, new_products: pd.DataFrame,
          seed: int = 42, shift_days: int = 0, stats: dict | None = None) -> tuple[list[dict], list[dict]]:
    """(orders, customers) mới. `shift_days` dời mọi ngày nghiệp vụ (đơn, ngày mua cuối, ngày tham gia).
    `stats` (nếu truyền) nhận `fan_in` (số sản phẩm nguồn dồn vào mỗi sản phẩm đích) và `mapping` (cũ -> mới)."""
    used = Counter(it["product_id"] for o in orders for it in o["items"])
    mapper = _Mapper(old_products, new_products, used, Random(seed))
    old = old_products.set_index("product_id")
    for pid in sorted(used):                                    # thứ tự cố định -> tất định
        mapper.mapping[pid] = mapper.map(old.loc[pid])
    catalog = mapper.new

    new_orders = []
    for o in orders:
        qty: dict[str, int] = {}
        for it in o["items"]:
            target = mapper.mapping[it["product_id"]]
            qty[target] = qty.get(target, 0) + int(it["quantity"])
        items = []
        for pid, q in qty.items():
            unit = int(catalog.at[pid, "sale_price"])
            items.append({"product_id": pid, "product_name": catalog.at[pid, "product_name_vn"], "quantity": q,
                          "unit_price": unit, "line_total": unit * q})
        subtotal = sum(i["line_total"] for i in items)
        voucher = VOUCHERS[o["voucher_code"]][0] if o.get("voucher_code") else None
        discount, shipping, total = order_money(subtotal, o["channel"], voucher)
        new_orders.append({
            "order_id": o["order_id"], "customer_id": o["customer_id"], "order_date": _shift(o["order_date"], shift_days),
            "status": o["status"], "channel": o["channel"], "payment_method": o["payment_method"],
            "shipping_address": o["shipping_address"], "items": items, "item_count": sum(i["quantity"] for i in items),
            "subtotal": subtotal, "voucher_code": voucher, "discount": discount, "shipping_fee": shipping, "total": total,
        })

    agg: dict[str, list] = {}
    for o in new_orders:
        if o["status"] == "Hoàn thành":
            a = agg.setdefault(o["customer_id"], [0, 0, None])
            a[0] += o["total"]
            a[1] += 1
            a[2] = max(a[2] or "", o["order_date"])
    new_customers = []
    for c in customers:
        spent, count, last = agg.get(c["customer_id"], [0, 0, None])
        new_customers.append({**c, "joined_at": _shift(c.get("joined_at"), shift_days), "total_spent": spent,
                              "order_count": count, "last_order_date": last, "membership_tier": tier_of(spent)})
    if stats is not None:
        stats.update(fan_in=mapper.fan_in, mapping=mapper.mapping)
    return new_orders, new_customers
