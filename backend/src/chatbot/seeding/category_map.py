"""Cây danh mục web (level 2/3/4) -> `category` (loại sản phẩm khách gọi) và `category_group` (5 ngành hàng).

Bộ từ vựng giữ đúng của bản Hasaki trước đây (routine, prompt, docstring tool khớp chính xác chuỗi). Bảng
`CATEGORY_BY_LEVEL` lập từ đa số phiếu của 6.673 sản phẩm Hasaki trên cùng cây danh mục, rồi sửa tay những chỗ phiếu
bầu sai (vd. "Tẩy Tế Bào Chết Da Mặt" bị gán "Tẩy tế bào chết cơ thể", "Máy rửa mặt" bị gán "Sữa rửa mặt").
`NAME_RULES` chỉ áp trong vài nhóm lẫn loại (kem / dầu dưỡng, dụng cụ khác...) theo cụm từ trong tên sản phẩm.
"""
from __future__ import annotations

import re

GROUPS = ("Chăm Sóc Da Mặt", "Trang Điểm", "Chăm Sóc Cơ Thể", "Chăm Sóc Cá Nhân", "Chăm Sóc Tóc Và Da Đầu")

# level_2 không thuộc 5 ngành -> ngành chuẩn
GROUP_BY_LEVEL2 = {"Nước Hoa": "Chăm Sóc Cơ Thể", "Đồ Dùng Phòng Tắm": "Chăm Sóc Cơ Thể"}

# (level_3, level_4) -> category
CATEGORY_BY_LEVEL = {
    # Chăm sóc da mặt
    ("Mặt Nạ", "Mặt Nạ Giấy"): "Mặt nạ",
    ("Mặt Nạ", "Mặt Nạ Rửa"): "Mặt nạ",
    ("Mặt Nạ", "Mặt Nạ Ngủ"): "Mặt nạ",
    ("Mặt Nạ", "Mặt Nạ Lột"): "Mặt nạ",
    ("Dưỡng Mắt", "Mặt Nạ Mắt"): "Mặt nạ",
    ("Dưỡng Môi", "Mặt Nạ Môi"): "Mặt nạ",
    ("Đặc Trị", "Serum / Tinh Chất"): "Serum / Tinh chất",
    ("Đặc Trị", "Hỗ Trợ Trị Mụn"): "Trị mụn / Miếng dán mụn",
    ("Đặc Trị", "Sản Phẩm Đặc Trị Khác"): "Trị mụn / Miếng dán mụn",
    ("Dưỡng Ẩm", "Kem / Gel / Dầu Dưỡng"): "Kem dưỡng da mặt",
    ("Dưỡng Ẩm", "Xịt Khoáng"): "Xịt khoáng",
    ("Dưỡng Ẩm", "Lotion / Sữa Dưỡng"): "Lotion / Nước dưỡng",
    ("Dưỡng Mắt", "Serum / Kem Dưỡng Mắt"): "Kem mắt",
    ("Chống Nắng Da Mặt", "Chưa phân loại"): "Kem chống nắng",
    ("Làm Sạch Da", "Sữa Rửa Mặt"): "Sữa rửa mặt",
    ("Làm Sạch Da", "Toner / Nước Cân Bằng Da"): "Toner / Nước cân bằng",
    ("Làm Sạch Da", "Tẩy Trang Mặt"): "Tẩy trang",
    ("Làm Sạch Da", "Tẩy Tế Bào Chết Da Mặt"): "Tẩy tế bào chết da mặt",
    ("Dưỡng Môi", "Tẩy Tế Bào Chết Môi"): "Tẩy tế bào chết môi",
    ("Dụng Cụ / Phụ Kiện Chăm Sóc Da", "Bông Tẩy Trang"): "Tẩy trang",
    ("Dụng Cụ / Phụ Kiện Chăm Sóc Da", "Dụng Cụ / Máy Rửa Mặt"): "Dụng cụ chăm sóc da",
    ("Dụng Cụ / Phụ Kiện Chăm Sóc Da", "Dụng Cụ Chăm Sóc Khác"): "Dụng cụ chăm sóc da",
    # Trang điểm
    ("Dụng Cụ Trang Điểm", "Cọ Trang Điểm"): "Dụng cụ trang điểm",
    ("Dụng Cụ Trang Điểm", "Bông / Mút Trang Điểm"): "Dụng cụ trang điểm",
    ("Dụng Cụ Trang Điểm", "Dụng Cụ Trang Điểm Khác"): "Dụng cụ trang điểm",
    ("Dụng Cụ Trang Điểm", "Miếng Dán Kích Mí"): "Dụng cụ trang điểm",
    ("Dụng Cụ Trang Điểm", "Bấm Mi"): "Dụng cụ trang điểm",
    ("Dụng Cụ Trang Điểm", "Mi Giả"): "Mascara / Lông mi",
    ("Dụng Cụ Trang Điểm", "Nhíp / Dao Cạo"): "Dao cạo / Cạo râu",
    ("Dụng Cụ Trang Điểm", "Giấy Thấm Dầu"): "Khăn giấy / Bông",
    ("Trang Điểm Môi", "Son Kem / Tint"): "Son kem / Tint",
    ("Trang Điểm Môi", "Son Bóng"): "Son kem / Tint",
    ("Trang Điểm Môi", "Son Thỏi"): "Son thỏi",
    ("Trang Điểm Môi", "Son Dưỡng Môi"): "Son dưỡng môi",
    ("Trang Điểm Mặt", "Má Hồng"): "Má hồng",
    ("Trang Điểm Mặt", "Phấn Phủ"): "Phấn phủ",
    ("Trang Điểm Mặt", "Phấn Nền"): "Phấn phủ",
    ("Trang Điểm Mặt", "Phấn Nước Cushion"): "Phấn nước / Cushion",
    ("Trang Điểm Mặt", "Xịt Khoá Makeup"): "Xịt khóa nền",
    ("Trang Điểm Mặt", "Tạo Khối / Highlight"): "Tạo khối / Highlight",
    ("Trang Điểm Mặt", "Che Khuyết Điểm"): "Che khuyết điểm",
    ("Trang Điểm Mặt", "Kem Nền"): "Kem nền",
    ("Trang Điểm Mặt", "BB / CC Cream"): "Kem nền",
    ("Trang Điểm Mặt", "Kem Lót"): "Kem lót",
    ("Trang Điểm Mắt", "Phấn Mắt"): "Phấn mắt",
    ("Trang Điểm Mắt", "Mascara"): "Mascara / Lông mi",
    ("Trang Điểm Mắt", "Kẻ Mắt"): "Kẻ mắt",
    ("Trang Điểm Mắt", "Kẻ Mày"): "Kẻ mày",
    ("Trang Điểm Móng", "Dụng Cụ / Phụ Kiện Làm Móng"): "Dụng cụ làm móng",
    # Cơ thể
    ("Dưỡng Thể", "Chưa phân loại"): "Dưỡng thể",
    ("Sữa Tắm", "Chưa phân loại"): "Sữa tắm",
    ("Khử Mùi", "Chưa phân loại"): "Khử mùi",
    ("Tẩy Tế Bào Chết Body", "Chưa phân loại"): "Tẩy tế bào chết cơ thể",
    ("Dưỡng Da Tay / Chân", "Chưa phân loại"): "Kem tay / chân",
    ("Chống Nắng Cơ Thể", "Chưa phân loại"): "Kem chống nắng",
    ("Tẩy Lông / Triệt Lông", "Dụng Cụ Tẩy Lông"): "Dao cạo / Cạo râu",
    ("Tẩy Lông / Triệt Lông", "Kem Tẩy Lông"): "Triệt lông / Wax",
    ("Nước Hoa Nữ", "Chưa phân loại"): "Nước hoa",
    ("Nước Hoa Nam", "Chưa phân loại"): "Nước hoa",
    ("Nước Hoa Vùng Kín", "Chưa phân loại"): "Nước hoa",
    ("Xịt Thơm Toàn Thân", "Chưa phân loại"): "Nước hoa",
    ("Bông Tắm / Phụ Kiện Tắm", "Chưa phân loại"): "Phụ kiện tắm",
    # Tóc
    ("Dầu Gội Và Dầu Xả", "Dầu Gội"): "Dầu gội",
    ("Dầu Gội Và Dầu Xả", "Dầu Gội Khô"): "Dầu gội",
    ("Dầu Gội Và Dầu Xả", "Dầu Xả"): "Dầu xả",
    ("Dầu Gội Và Dầu Xả", "Dầu Gội Xả 2in1"): "Bộ gội xả",
    ("Dưỡng Tóc", "Mặt Nạ / Kem Ủ Tóc"): "Dưỡng tóc / Ủ tóc",
    ("Dưỡng Tóc", "Serum / Dầu Dưỡng Tóc"): "Dưỡng tóc / Ủ tóc",
    ("Dưỡng Tóc", "Xịt Dưỡng Tóc"): "Dưỡng tóc / Ủ tóc",
    ("Phụ Kiện Tóc", "Chưa phân loại"): "Phụ kiện tóc",
    ("Dụng Cụ Chăm Sóc Tóc", "Máy Tạo Kiểu Tóc"): "Dụng cụ chăm sóc tóc",
    ("Dụng Cụ Chăm Sóc Tóc", "Lược"): "Dụng cụ chăm sóc tóc",
    ("Thuốc Nhuộm Tóc", "Chưa phân loại"): "Nhuộm tóc",
    ("Tẩy Tế Bào Chết Da Đầu", "Chưa phân loại"): "Tẩy tế bào chết da đầu",
    ("Sản Phẩm Tạo Kiểu Tóc", "Chưa phân loại"): "Tạo kiểu tóc",
    # Cá nhân
    ("Chăm Sóc Phụ Nữ", "Băng Vệ Sinh"): "Băng vệ sinh",
    ("Chăm Sóc Phụ Nữ", "Dung Dịch Vệ Sinh"): "Dung dịch vệ sinh",
    ("Chăm Sóc Phụ Nữ", "Dưỡng Vùng Kín"): "Dung dịch vệ sinh",
    ("Chăm Sóc Phụ Nữ", "Miếng Dán Ngực"): "Miếng dán ngực",
    ("Chăm Sóc Răng Miệng", "Kem Đánh Răng"): "Kem đánh răng",
    ("Chăm Sóc Răng Miệng", "Nước Súc Miệng"): "Nước súc miệng",
    ("Chăm Sóc Răng Miệng", "Hỗ Trợ Trắng Răng"): "Chăm sóc răng miệng",
    ("Chăm Sóc Răng Miệng", "Xịt Thơm Miệng"): "Chăm sóc răng miệng",
    ("Chăm Sóc Sức Khỏe", "Sản Phẩm Chăm Sóc Khác"): "Dụng cụ chăm sóc cá nhân",
    ("Chăm Sóc Sức Khỏe", "Nước Rửa Tay / Diệt Khuẩn"): "Rửa tay / Sát khuẩn",
    ("Chăm Sóc Sức Khỏe", "Khẩu Trang"): "Khẩu trang",
    ("Khăn Giấy / Khăn Ướt", "Chưa phân loại"): "Khăn giấy / Bông",
    ("Cạo Râu", "Dao Cạo Râu"): "Dao cạo / Cạo râu",
}

# Cụm từ trong tên, chỉ xét trong các loại ghi ở khoá: (loại gốc) -> [(mẫu tên, loại mới)]
NAME_RULES = {
    "Kem dưỡng da mặt": [(r"^(?:dầu dưỡng|tinh dầu)\b|\bfacial oil\b|\bface oil\b", "Dầu dưỡng da")],
    "Trị mụn / Miếng dán mụn": [(r"\bsẹo\b|\bscar\b", "Trị mụn / Miếng dán mụn")],
    "Dụng cụ chăm sóc da": [(r"\bmáy cạo râu\b", "Dao cạo / Cạo râu")],
    "Dụng cụ chăm sóc cá nhân": [(r"\bbông tắm\b|\blưới tạo bọt\b|\bgăng tay\b", "Phụ kiện tắm"),
                                 (r"\bnhíp\b|\bkéo tỉa\b|\blấy mụn\b", "Dụng cụ chăm sóc da"),
                                 (r"\bcắt móng\b", "Dụng cụ làm móng")],
}
# Bộ nhiều sản phẩm chăm sóc (không tính bộ cọ / bộ bông mút): mọi ngành trừ trang điểm
COMBO = re.compile(r"^(?:combo|bộ sản phẩm|bộ (?:dưỡng|chăm sóc)\b.*\b\d+ món)|\btravel kit\b|\bgift set\b", re.IGNORECASE)


def map_category(level2, level3, level4, name: str) -> tuple[str | None, str | None]:
    """(category, category_group); (None, None) nếu không xếp được (dòng sẽ bị bỏ khi làm sạch)."""
    category = CATEGORY_BY_LEVEL.get((level3, level4))
    if category is None or not level2:
        return None, None
    group = GROUP_BY_LEVEL2.get(level2, level2)
    if group not in GROUPS:
        return None, None
    for pattern, new in NAME_RULES.get(category, []):
        if re.search(pattern, name or "", re.IGNORECASE):
            category = new
            break
    if group != "Trang Điểm" and COMBO.search(name or ""):
        category = "Bộ / Combo nhiều loại"
    return category, group
