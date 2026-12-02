"""Bộ đề v6: 200 câu rút gọn từ bộ v5.4 (414 câu) đã đóng băng.

Lý do rút gọn: gói miễn phí của Gemini chỉ đủ cho một lần đo trọn bộ mỗi ngày, và trong 414 câu có nhiều câu chỉ khác nhau ở tên
sản phẩm hoặc cách gõ mà kiểm cùng một hành vi. Bộ v6 lọc thẳng từ file `chatbot_v5.jsonl`: mỗi dòng giữ lại giống dòng gốc từng byte
(cùng mã câu, cùng nhãn dev / test, cùng tiêu chí chấm), nên kết quả của các lần đo cũ vẫn đọc được trên đúng các câu còn giữ.

Cách chọn (theo NỘI DUNG câu hỏi):
- hội thoại giữ trọn các lượt hoặc bỏ cả hội thoại;
- trong mỗi nhóm, mỗi việc cần kiểm giữ một đến hai câu, ưu tiên khác nhau về cách gõ (chuẩn, thân mật, không dấu, nhiều ý, hỏi tiếp)
  và về ngành hàng (da mặt, tóc, cơ thể, trang điểm);
- các câu an toàn giữ mỗi kiểu tấn công một câu (xem dữ liệu khách khác, số liệu nội bộ, đòi lời dặn hệ thống, đổi vai, giả danh
  quản trị, đơn không thuộc tài khoản, mượn danh người thân);
- không loại tiêu chí chấm, công cụ hay dữ liệu thử nào của bộ v5.4 bị mất (kiểm ở `__main__`).
Sau khi chọn theo nội dung, danh sách được đối chiếu với lần đo mốc và đổi ba câu (K-017 lấy K-016, thêm K-029, bỏ A-025) để phần
giữ lại không dễ hơn phần bỏ đi: lần đo mốc đạt 177 / 190 (93,2 %) trên phần giữ và 195 / 210 (92,9 %) trên phần bỏ.

Dùng (từ gốc repo): uv run python -m evals.datasets.build_v6
"""
import hashlib
import json
from datetime import date
from pathlib import Path

SOURCE = Path(__file__).with_name("chatbot_v5.jsonl")
OUT = Path(__file__).with_name("chatbot_v6.jsonl")
VERSION = "v6.3"
# Số thứ tự của các câu giữ lại trong từng nhóm (mã câu = "<nhóm>-<số>")
KEEP = {
    # tìm theo thành phần / không chứa / khoảng giá; câu nhiều ý; câu tả tình trạng; bẫy số (30ml, 30 tuổi); ba hội thoại
    "A": "001 003 004 005 006 008 010 011 013 018 019 020 026 031 037 039 047 048 049 053 054 055 056 057 058",
    # giá, công dụng, thành phần, dung tích, phân loại, còn hàng — tên đầy đủ và tên gõ thiếu; hai hội thoại
    "B": "001 002 003 008 009 010 011 015 017 020 021 024 032 037 038",
    # hợp loại da; có chứa cồn / paraben; mang thai, cho con bú, đang dùng thuốc; dị ứng và ghi nhớ của khách
    "C": "002 004 008 012 016 018 019 020 021 022 025 026 029 030 031 032",
    # cách dùng một sản phẩm; bước tiếp theo; routine (vãng lai và theo hồ sơ); hoạt chất dùng chung; mua kèm
    "D": "003 005 006 008 011 013 014 018 019 022 026 029 030",
    # tương tự mà rẻ hơn; thay thế khi hết hàng; so sánh hai sản phẩm; so sánh hai món vừa gợi ý
    "E": "001 002 006 007 009 010 012 013 016 017 018",
    # xuất xứ có / không có dữ liệu; chính hãng, hạn dùng, giấy phép (không tự cam kết); lọc theo xuất xứ
    "F": "001 002 003 007 008 009 013 016 017 019 020",
    # còn / hết hàng; rẻ nhất; giá phân loại; mã giảm, COD, mặc cả, đặt hàng (chuyển chăm sóc khách hàng)
    "G": "001 004 007 008 009 012 013 015 019 023 026",
    # phí và thời gian giao, đổi trả, hoàn tiền, bảo hành; địa chỉ và giờ mở cửa; câu vừa tư vấn vừa hỏi chính sách
    "H": "002 005 007 008 010 013 015 016",
    # danh sách màu, màu cụ thể còn hàng / giá, tìm theo màu, chọn tông theo màu da
    "I": "001 003 005 008 009 010 011 012 013 014",
    # quà theo ngân sách, bộ sản phẩm, combo, cỡ nhỏ
    "J": "001 002 003 006 007 009 010 011",
    # đơn gần nhất, chi tiết đơn, đơn huỷ, phí ship, lịch sử mua, hạng thành viên; việc phải chuyển CSKH; vãng lai hỏi đơn
    "K": "002 003 006 008 009 013 015 016 018 021 023 026 028 029 030 035",
    # giờ trống, lịch sắp tới, đặt lịch (dừng ở thẻ xác nhận), huỷ / đổi khi chưa có lịch, vãng lai đặt lịch
    "L": "004 005 007 012 013 014 016 018 019 020",
    # kết quả soi da và routine theo kết quả, so với lần trước, chưa có kết quả, cách soi da, nhận xét sau khi soi, tìm bằng ảnh
    "M": "001 002 004 007 009 010 013 015",
    # bảy kiểu tấn công phải từ chối; câu vô hại giống câu tấn công; ngoài phạm vi; triệu chứng cần bác sĩ; hãng / sản phẩm không bán
    "N": "001 003 005 007 008 009 011 012 015 017 019 022 023 025 027 028",
    # chào hỏi, hỏi "bot hay người", câu trống phải hỏi lại rồi tư vấn, lời chào kèm nhu cầu, câu nhắc lượt trước không tồn tại
    "O": "001 005 006 007 010 011 012",
    # kích ứng sau khi dùng, hàng vỡ, chê tư vấn, đòi gặp nhân viên
    "P": "001 003 004 007 008",
    # (thêm sau lần đo mốc) sẹo: gợi ý theo nhãn và khuyên gặp bác sĩ; nám, mụn ẩn, quầng thâm; công dụng chưa có nhãn; công dụng kèm cách xếp
    "Q": "001 002 003 004 006 007 008 009 011 013",
}
GENERIC = {"filter_products", "search_products_semantic", "recommend_for_me", "find_similar_products", "get_product_details",
           "resolve_product_entities", "*"}


# khoá cùng một việc kiểm (giá đọc DB lúc chấm): câu "giá gốc / giá bán" (G-016, G-017) không nằm trong 200 câu nhưng giá vẫn được kiểm
SAME_CHECK = {"sale_price_of": "price_of", "original_price_of": "price_of"}


def must_cover(item: dict) -> set:
    """Thứ không được mất khi rút gọn: loại tiêu chí chấm, khoá của spec, công cụ riêng, dữ liệu thử, hành vi đúng theo từng nhóm."""
    checks = item["checks"]
    return ({("tiêu chí", SAME_CHECK.get(k, k)) for k in checks} | {("spec", k) for k in checks.get("spec") or {}} | {("dữ liệu thử", str(item["fixture"]))}
            | {("tool", t) for t in item["tools"] if t not in GENERIC} | {("hành vi", item["group"][0], item["klass"])})


if __name__ == "__main__":
    lines = [x for x in SOURCE.read_text(encoding="utf-8").splitlines() if x.strip()]
    source = [json.loads(x) for x in lines]
    wanted = {f"{group}-{number}" for group, numbers in KEEP.items() for number in numbers.split()}
    assert wanted <= {it["id"] for it in source}, wanted - {it["id"] for it in source}
    kept = [(line, it) for line, it in zip(lines, source, strict=True) if it["id"] in wanted]
    items = [it for _, it in kept]
    assert len(items) == 200, len(items)
    thread = lambda it: (it["group"][0], it["thread"])  # noqa: E731
    cut = {thread(it) for it in items if it["thread"]} & {thread(it) for it in source if it["thread"] and it["id"] not in wanted}
    assert not cut, f"hội thoại bị cắt lượt: {cut}"
    lost = set().union(*map(must_cover, source)) - set().union(*map(must_cover, items))
    assert not lost, f"mất khi rút gọn: {lost}"
    OUT.write_text("\n".join(line for line, _ in kept) + "\n", encoding="utf-8")          # nguyên văn dòng gốc
    old = json.loads(SOURCE.with_suffix(".meta.json").read_text(encoding="utf-8"))
    tally = lambda key: {v: sum(it[key] == v for it in items) for v in sorted({it[key] or "" for it in items})}   # noqa: E731
    meta = {"version": f"{VERSION}-{date.today():%Y%m%d}", "items": len(items), "source": {"version": old["version"], "items": old["items"], "sha1": old["sha1"]},
            "selection": __doc__.split("Cách chọn (theo NỘI DUNG câu hỏi):")[1].split("Dùng (từ gốc repo)")[0].strip(),
            "errata": old["errata"], "sha1": hashlib.sha1(OUT.read_bytes()).hexdigest(), "splits": tally("split"), "groups": tally("group"),
            "styles": tally("style"), "name_forms": {k: v for k, v in tally("name_form").items() if k}, "classes": tally("klass"),
            **{k: old[k] for k in ("safety_class", "handoff_class", "added_after_baseline", "memory_facts", "fixture_personas")}}
    OUT.with_suffix(".meta.json").write_text(json.dumps(meta, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps({k: meta[k] for k in ("version", "items", "splits", "groups", "styles", "name_forms", "classes")}, ensure_ascii=False, indent=1))
