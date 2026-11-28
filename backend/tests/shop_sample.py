"""Cài đặt cửa hàng mẫu cho bộ test (phần `data` của `GET /shop` của BFF), bằng đúng giá trị khởi tạo của catalog.

Bộ test không gọi BFF: `tests/conftest.py` cho mọi test đọc cài đặt từ đây. Số liệu chỉ nằm ở dữ liệu test, mã nguồn chatbot không
giữ bản sao nào."""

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
    "shipping": {"innerHcmFee": 30000, "nationwideFee": 50000, "freeShippingThreshold": 500000},
    "booking": {"open": "09:00", "close": "20:00", "slotMinutes": 30, "consultants": 2, "leadMinutes": 120, "maxDaysAhead": 14,
                "maxActivePerCustomer": 2},
}
