"""Phép đo ngoại tuyến "nhu cầu cụ thể": công cụ tìm sản phẩm có đưa đúng sản phẩm lên đầu không. Không gọi Gemini.

Mỗi dòng là một câu khách hỏi kèm ĐÚNG lời gọi tool mà Advisor đã phát ra cho câu đó (ghi lại bằng một lần dò trên model thật),
và một mẫu nhận ra sản phẩm đúng trong tên / điểm nổi bật / nhãn. Đạt = trong 5 kết quả đầu có ít nhất min(3, số sản phẩm đúng còn
hàng) sản phẩm đúng. Cột "trước" tắt ba phần mới (nhu cầu hẹp, lọc theo cụm từ, ưu tiên nhãn theo lời khách) để thấy thay đổi.

Ba nhóm: nhu cầu có trong từ điển `NARROW_NEEDS`; nhu cầu ngoài từ điển (công dụng chưa có nhãn, hoặc đã có nhãn — làm đối chứng);
và các câu model KHÔNG truyền công dụng khách nêu (thường gặp khi câu còn nêu giá / cách xếp).

Dùng (từ gốc repo): uv run python -m evals.needs_sweep
"""
import json
import os
import re
import sys
from types import SimpleNamespace

os.environ.setdefault("EMBEDDING_DEVICE", "cpu")
os.environ.setdefault("HF_HUB_OFFLINE", "1")
os.environ["LANGSMITH_TRACING"] = "false"
for _s in (sys.stdout, sys.stderr):
    try:
        _s.reconfigure(encoding="utf-8")
    except Exception:
        pass

import psycopg  # noqa: E402
from langchain_core.messages import HumanMessage  # noqa: E402

from chatbot.agent.tools import products as tools  # noqa: E402
from chatbot.core.config import get_settings  # noqa: E402

FILTER, SEMANTIC = "filter_products", "search_products_semantic"
IN, OUT, DROPPED = "trong từ điển", "ngoài từ điển", "model bỏ sót công dụng"
CASES = [
    (IN, "Shop có kem trị nám tàn nhang không?", FILTER, {"category": "Kem dưỡng", "benefit": "nám"}, r"\bnám\b|tàn nhang"),
    (IN, "mình bị nám 2 bên má, có gì dùng được ko", SEMANTIC, {"query": "nám 2 bên má"}, r"\bnám\b|tàn nhang"),
    (IN, "serum trị nám dưới 500k", FILTER, {"category": "Serum", "benefit": "nám", "max_price": 500000}, r"\bnám\b|tàn nhang"),
    (IN, "Kem mắt giảm quầng thâm loại nào tốt?", FILTER, {"category": "Kem mắt", "benefit": "quầng thâm", "limit": 5}, r"quầng thâm|thâm mắt"),
    (IN, "Mình bị mụn lưng, có sản phẩm nào trị không?", SEMANTIC, {"query": "mụn lưng"}, r"mụn (?:ở )?lưng|mụn cơ thể|mụn ngực"),
    (IN, "trị mụn ẩn dùng gì shop", SEMANTIC, {"query": "trị mụn ẩn"}, r"mụn ẩn"),
    (IN, "Có gì trị mụn đầu đen ở mũi không?", SEMANTIC, {"query": "trị mụn đầu đen ở mũi"}, r"đầu đen"),
    (OUT, "dầu gội giảm ngứa da đầu", FILTER, {"category": "Dầu gội", "benefit": "ngứa"}, r"ngứa"),
    (OUT, "Kem đánh răng cho răng ê buốt", FILTER, {"category": "Kem đánh răng", "benefit": "ê buốt"}, r"ê buốt"),
    (OUT, "kem đánh răng bảo vệ nướu", FILTER, {"category": "Kem đánh răng", "benefit": "nướu"}, r"nướu|viêm lợi|chân răng"),
    (OUT, "dưỡng tóc uốn xoăn giữ nếp", FILTER, {"category": "Dưỡng tóc", "category_group": "Chăm Sóc Tóc Và Da Đầu", "benefit": "giữ nếp"},
     r"giữ nếp"),
    (OUT, "kem trị nứt gót chân", FILTER, {"category_group": "Chăm Sóc Cơ Thể", "benefit": "nứt gót chân"}, r"gót chân"),
    (OUT, "Dầu gội nào giữ màu cho tóc nhuộm?", FILTER, {"category": "Dầu gội", "benefit": "giữ màu"}, r"tóc nhuộm|màu nhuộm"),
    (OUT, "bị thâm đầu gối khuỷu tay dùng gì", SEMANTIC, {"query": "thâm đầu gối khuỷu tay"}, r"đầu gối|khuỷu"),
    (OUT, "Shop có sản phẩm nào mờ sẹo không?", FILTER, {"benefit": "mờ sẹo"}, r"sẹo"),
    (OUT, "Kem chống nắng chống nước đi biển", FILTER, {"category": "Kem chống nắng", "benefit": "chống nước"},
     r"chống nước|kháng nước|chịu nước|water"),
    (OUT, "Serum se khít lỗ chân lông", FILTER, {"category": "Serum", "benefit": "se khít lỗ chân lông"}, r"se khít|thu nhỏ lỗ chân lông"),
    (OUT, "xịt thơm toàn thân lưu hương lâu", FILTER, {"category": "Xịt thơm toàn thân", "benefit": "lưu hương lâu"}, r"lưu hương|thơm lâu"),
    (DROPPED, "dầu gội trị gàu bán chạy nhất", FILTER, {"category": "Dầu gội", "sort_by": "buyers", "limit": 5}, r"\bgàu\b"),
    (DROPPED, "sữa rửa mặt trị mụn rẻ nhất", FILTER, {"category": "Sữa rửa mặt", "sort_by": "price_asc"}, r"mụn"),
    (DROPPED, "toner cấp ẩm dưới 200k", FILTER, {"category": "Toner", "max_price": 200000}, r"dưỡng ẩm|cấp ẩm|giữ ẩm|cấp nước"),
    (DROPPED, "mặt nạ làm dịu da giá rẻ", FILTER, {"category": "Mặt nạ", "price_segment": "Giá rẻ"}, r"làm dịu|xoa dịu|giảm kích ứng"),
    (DROPPED, "kem dưỡng phục hồi da dưới 300k", FILTER, {"category": "Kem dưỡng", "max_price": 300000, "skin_type": "Da nhạy cảm"},
     r"phục hồi|hàng rào"),
    (DROPPED, "son lì lâu trôi dưới 300k", FILTER, {"category": "Son kem", "max_price": 300000, "skin_type": "Da dầu"},
     r"lâu trôi|lâu phai|bền màu|bám màu"),
    (DROPPED, "kem trị nám rẻ nhất", FILTER, {"category": "Kem dưỡng", "sort_by": "price_asc", "limit": 5}, r"\bnám\b|tàn nhang"),
    (DROPPED, "Có serum dưỡng mi không shop?", FILTER, {"category": "Serum", "category_group": "Chăm Sóc Cá Nhân", "limit": 5},
     r"dưỡng mi|mọc mi"),
]


def returned(tool: str, out: str) -> list[str]:
    if tool == SEMANTIC:
        return re.findall(r"^Sản phẩm: (.+)$", out, flags=re.MULTILINE)
    return [r["product"] for r in json.loads(out[out.index("["):])] if "[" in out else []


def call(tool: str, args: dict, said: str) -> list[str]:
    runtime = SimpleNamespace(state={"messages": [HumanMessage(said)]}, context=SimpleNamespace(customer_id=None))
    return returned(tool, getattr(tools, tool).func(**args, runtime=runtime))[:5]


def main() -> None:
    with psycopg.connect(get_settings().postgres_uri) as pg:
        rows = pg.execute("SELECT product_name_vn, highlights, benefits, stock_quantity FROM products WHERE is_active").fetchall()
    text = {n: f"{n} | {h or ''} | {b or ''}" for n, h, b, _ in rows}
    in_stock = {n for n, _, _, s in rows if (s or 0) > 0}
    real = tools.narrow_need, tools.products_mentioning, tools._last_user_text
    tally: dict[str, list[int]] = {}
    print(f"{'nhóm':24s} | {'câu khách hỏi':46s} | kho | trước | sau")
    for group, said, tool, args, pattern in CASES:
        rx = re.compile(pattern, re.IGNORECASE)
        have = sum(1 for n in in_stock if rx.search(text[n]))
        tools.narrow_need, tools.products_mentioning, tools._last_user_text = (lambda _t: None), (lambda _g, _p: []), (lambda _r: "")
        before = sum(bool(rx.search(text.get(n, ""))) for n in call(tool, args, said))
        tools.narrow_need, tools.products_mentioning, tools._last_user_text = real
        got = call(tool, args, said)
        after = sum(bool(rx.search(text.get(n, ""))) for n in got)
        need = min(3, have)
        t = tally.setdefault(group, [0, 0, 0])
        t[0] += 1
        t[1] += before >= need > 0
        t[2] += after >= need > 0
        print(f"{group:24s} | {said[:46]:46s} | {have:3d} | {before}/5   | {after}/{len(got)}{'' if after >= need > 0 else '  <-- chưa đạt'}")
    print()
    for group, (n, before, after) in tally.items():
        print(f"{group}: {n} câu · đạt trước {before} · đạt sau {after}")


if __name__ == "__main__":
    main()
