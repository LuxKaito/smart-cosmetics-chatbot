"""Dữ liệu cửa hàng mẫu cho bộ test, bằng đúng giá trị khởi tạo của catalog / content:
- `SAMPLE_SHOP`: phần `data` của `GET /shop` của BFF;
- `SAMPLE_VOUCHERS`: phần `data` của `GET /vouchers`;
- `SAMPLE_POLICY`: phần `data` của `GET /content/posts/chinh-sach-doi-tra`.

Bộ test không gọi BFF: `tests/conftest.py` cho mọi test đọc từ đây. Số liệu chỉ nằm ở dữ liệu test, mã nguồn chatbot không giữ bản
sao nào."""

SAMPLE_SHOP = {
    "shop": {
        "name": "LuxBerry Beauty",
        "address": "225 Đường Phạm Văn Chiêu, An Hội Tây, Hồ Chí Minh, Vietnam",
        "hotline": "19006750",
        "email": "luxberry.shop168@gmail.com",
        "mapsUrl": "https://www.google.com/maps/search/?api=1&query=LuxBerry%20Beauty%20225%20%C4%90%C6%B0%E1%BB%9Dng%20Ph%E1%BA%A1m%20V%C4%83n%20Chi%C3%AAu",
        "openingHours": "08:00 - 22:00 hằng ngày",
        "websiteUrl": "http://localhost:3000",
    },
    "shipping": {"innerHcmFee": 30000, "nationwideFee": 50000, "freeShippingThreshold": 500000,
                 "innerProvinces": ["Hồ Chí Minh", "Sài Gòn", "HCM", "TPHCM", "SG"],
                 "innerDays": {"min": 1, "max": 2}, "nationwideDays": {"min": 3, "max": 5}},
    "booking": {"open": "09:00", "close": "20:00", "slotMinutes": 30, "consultants": 2, "leadMinutes": 120, "maxDaysAhead": 14,
                "maxActivePerCustomer": 2,
                "services": [
                    {"code": "soi_da", "name": "Soi da & tư vấn chăm sóc da 1:1", "minutes": 30,
                     "description": "Chuyên viên soi da, đánh giá tình trạng da và gợi ý cách chăm sóc phù hợp với riêng bạn.",
                     "prepare": ["Để mặt mộc hoặc trang điểm thật nhẹ để chuyên viên xem da chính xác hơn.",
                                 "Mang theo (hoặc chụp ảnh) các sản phẩm bạn đang dùng.",
                                 "Ghi lại những thành phần từng làm bạn kích ứng, nếu có."], "active": True},
                    {"code": "tu_van_routine", "name": "Tư vấn routine & sản phẩm cá nhân hoá", "minutes": 45,
                     "description": "Xây dựng chu trình chăm sóc da và chọn sản phẩm hợp với làn da, mục tiêu, ngân sách của bạn.",
                     "prepare": ["Nghĩ trước mục tiêu chăm da và khoảng ngân sách mỗi tháng.",
                                 "Mang theo (hoặc chụp ảnh) các sản phẩm bạn đang dùng.",
                                 "Ghi lại những thành phần từng làm bạn kích ứng, nếu có."], "active": True},
                ]},
    "payment": {"methods": {"cod": True, "sepay": True}},
}

SAMPLE_VOUCHERS = {"items": [
    {"code": "LUX10", "name": "Giảm 10% đơn đầu", "description": None, "discountType": "percent", "discountValue": 10,
     "minOrderValue": 300000, "maxDiscount": 50000, "startDate": "2026-11-01T00:00:00.000Z", "endDate": "2026-12-31T16:59:59.000Z",
     "usageLimit": 100, "usedCount": 12, "perUserLimit": 1, "isActive": True},
    {"code": "FREESHIP30", "name": "", "description": None, "discountType": "fixed", "discountValue": 30000, "minOrderValue": 0,
     "maxDiscount": None, "startDate": "2026-11-01T00:00:00.000Z", "endDate": "2026-12-15T16:59:59.000Z", "usageLimit": 0,
     "usedCount": 0, "perUserLimit": 1, "isActive": True},
]}

SAMPLE_POLICY = {"post": {
    "type": "POLICY", "title": "Chính sách đổi trả", "slug": "chinh-sach-doi-tra", "contentFormat": "HTML",
    "content": ("<h2>1. Điều kiện đổi trả</h2>\n<p>Sản phẩm còn nguyên tem, nhãn, bao bì và chưa qua sử dụng.</p>\n"
                "<h2>2. Thời gian hỗ trợ đổi trả</h2>\n<p>LuxBerry hỗ trợ yêu cầu đổi trả trong vòng 7 ngày kể từ ngày nhận hàng.</p>\n"
                "<h2>5. Quy trình đổi trả</h2>\n<p>Liên hệ CSKH, cung cấp mã đơn và hình ảnh sản phẩm.</p>"),
}}
